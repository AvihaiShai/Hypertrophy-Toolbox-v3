"""
Program Backup / Program Library API routes.

Provides endpoints for creating, listing, restoring, deleting, and browsing
program backups.
"""
from typing import Any, List, Optional

from flask import Blueprint, request, jsonify, render_template
from utils.errors import success_response, error_response, validation_error_response
from utils.measurement_units import get_measurement_system
from utils.logger import get_logger
from utils.program_backup import (
    BACKUP_CONTENTS_MISSING,
    NOTHING_TO_RESTORE,
    RESTORE_CONFIRMATION_STALE,
    BackupContentsMissing,
    BackupLeaveOutRefused,
    BackupRestoreRefused,
    create_backup,
    list_backups,
    get_backup_details,
    restore_backup_with_counts,
    delete_backup,
    update_backup_metadata,
    get_active_program_count,
    initialize_backup_tables,
)

program_backup_bp = Blueprint('program_backup', __name__)
logger = get_logger()


@program_backup_bp.route('/backup', methods=['GET'])
def backup_center():
    """Render the dedicated backup center page."""
    try:
        backups = list_backups()
        manual_backups = [backup for backup in backups if backup.get('backup_type') != 'auto']
        auto_backups = [backup for backup in backups if backup.get('backup_type') == 'auto']

        return render_template(
            'backup.html',
            measurement_system=get_measurement_system(),
            active_program_count=get_active_program_count(),
            initial_backup_count=len(backups),
            initial_manual_count=len(manual_backups),
            initial_auto_count=len(auto_backups),
            latest_manual_backup=manual_backups[0] if manual_backups else None,
            latest_auto_backup=auto_backups[0] if auto_backups else None,
        )
    except Exception:
        logger.exception("Error loading backup center page")
        return render_template(
            "error.html",
            error_title="Server Error",
            error_code=500,
            error_message="Unable to load backup center.",
        ), 500


@program_backup_bp.route('/api/backups', methods=['GET'])
def api_list_backups():
    """
    List all saved program backups.
    
    Returns:
        JSON list of backup metadata objects with:
        - id: Backup ID
        - name: Backup name
        - note: Optional note
        - backup_type: 'manual' or 'auto'
        - item_count: Number of exercises in backup
        - created_at: Local time the backup was saved, ISO 8601 without an offset
    """
    try:
        backups = list_backups()
        logger.debug(f"Listed {len(backups)} backups")
        return jsonify(success_response(data=backups))
    except Exception as e:
        logger.exception("Error listing backups")
        return error_response("INTERNAL_ERROR", "Failed to list backups", 500)


@program_backup_bp.route('/api/backups', methods=['POST'])
def api_create_backup():
    """
    Create a new backup of the current active program.
    
    Request body:
        {
            "name": "My Backup Name" (required),
            "note": "Optional description"
        }
    
    Returns:
        JSON with backup metadata including id, name, item_count
    """
    try:
        data = request.get_json()
        if not data:
            return error_response("VALIDATION_ERROR", "No data provided", 400)
        
        name = data.get('name', '').strip()
        if not name:
            return error_response("VALIDATION_ERROR", "Backup name is required", 400)
        
        note = data.get('note')
        
        logger.info(
            "Creating backup",
            extra={'backup_name': name, 'has_note': bool(note)}
        )
        
        backup = create_backup(name=name, note=note, backup_type='manual')
        
        return jsonify(success_response(
            data=backup,
            message=f"Backup '{name}' created successfully with {backup['item_count']} exercises"
        ))
        
    except ValueError as e:
        logger.warning(f"Validation error creating backup: {e}")
        return validation_error_response(e)
    except Exception as e:
        logger.exception("Error creating backup")
        return error_response("INTERNAL_ERROR", "Failed to create backup", 500)


@program_backup_bp.route('/api/backups/<int:backup_id>', methods=['GET'])
def api_get_backup(backup_id: int):
    """
    Get detailed information about a specific backup.
    
    Args:
        backup_id: The ID of the backup to retrieve
    
    Returns:
        JSON with backup metadata and list of items
    """
    try:
        backup = get_backup_details(backup_id)
        
        if not backup:
            return error_response("NOT_FOUND", f"Backup with id {backup_id} not found", 404)
        
        return jsonify(success_response(data=backup))
        
    except Exception as e:
        logger.exception(f"Error getting backup details for id {backup_id}")
        return error_response("INTERNAL_ERROR", "Failed to get backup details", 500)


_LEAVE_OUT_ITEM_IDS_MESSAGE = "leave_out_item_ids must be a non-empty list of distinct backup item ids"

_LEAVE_OUT_REFUSED_ENDINGS = {
    RESTORE_CONFIRMATION_STALE: (
        "The backup no longer has rows that restore refuses, so confirm the restore again."
    ),
    NOTHING_TO_RESTORE: (
        "Every row that could be restored holds execution settings that cannot be restored, "
        "so leaving them out would restore nothing."
    ),
}


def _not_restored_opening(backup_name: str) -> str:
    return (
        f"Backup '{backup_name}' was not restored. Your current plan and workout "
        "log were preserved; nothing was changed. "
    )


def _restore_refused_message(refused: BackupRestoreRefused) -> str:
    """Build the refusal message; it names every problem, so it is complete without ``error.rows``."""
    named_rows = "; ".join(
        f"{row['routine']} / {row['exercise']}: {row['problem']}" for row in refused.rows
    )
    return (
        _not_restored_opening(refused.backup_name)
        + f"{refused.row_count} row(s) hold execution settings that cannot be restored: "
        f"{named_rows}. "
        "The backup itself was left unchanged; it cannot be restored in full until these "
        "values are corrected."
    )


def _parse_leave_out_item_ids(value: Any) -> Optional[List[int]]:
    """Return the ids if ``value`` is a non-empty list of distinct positive integers, else ``None``."""
    if not isinstance(value, list) or not value:
        return None
    if not all(isinstance(item, int) and not isinstance(item, bool) and item > 0 for item in value):
        return None
    if len(set(value)) != len(value):
        return None
    return value


@program_backup_bp.route('/api/backups/<int:backup_id>/restore', methods=['POST'])
def api_restore_backup(backup_id: int):
    """
    Restore a backup to the active program (replace mode).

    This will clear the current active program and load the backup.
    Any exercises that no longer exist in the catalog will be skipped.
    A backup holding an execution value restore cannot interpret is refused
    whole, with nothing changed (ADR-015), unless the request leaves out
    exactly the refused rows (#819). A backup that was saved with items but no
    longer stores any is always refused (#1025); one saved from an empty plan is not.

    Args:
        backup_id: The ID of the backup to restore

    Request body (optional; a missing, malformed or non-object body is a normal restore):
        {"leave_out_item_ids": [<id>, ...]} -- the refused backup item ids to leave
        out, as returned in error.refused_item_ids. Anything but a non-empty list of
        distinct positive integers is a 400 VALIDATION_ERROR.

    Returns:
        JSON with restore results:
        - restored_count: Number of items successfully restored
        - skipped: List of exercises that were skipped
        - invalid: List of rows skipped for an out-of-bounds value, then the
          rows left out, each with its joined problems as the reason
        - backup_name: Name of the restored backup
        - backup_id: ID of the restored backup

        400 VALIDATION_ERROR with error.reason "RESTORE_REFUSED", error.rows,
        error.refused_item_ids and error.restorable_count when the restore is
        refused, including when leave_out_item_ids does not match the refused rows.
        400 VALIDATION_ERROR with error.reason "RESTORE_CONFIRMATION_STALE" when
        leave_out_item_ids is sent but nothing is refused, or "NOTHING_TO_RESTORE"
        when leaving the refused rows out would restore no row.
        400 VALIDATION_ERROR with error.reason "BACKUP_CONTENTS_MISSING" when the
        backup was saved with items but none are stored, even if valid
        leave_out_item_ids are sent. Nothing is changed in any of these cases.
    """
    try:
        logger.info(f"Restoring backup {backup_id}")

        leave_out_item_ids: Optional[List[int]] = None
        body = request.get_json(silent=True)
        if isinstance(body, dict) and 'leave_out_item_ids' in body:
            leave_out_item_ids = _parse_leave_out_item_ids(body['leave_out_item_ids'])
            if leave_out_item_ids is None:
                logger.warning(
                    "Invalid leave_out_item_ids in restore request",
                    extra={'backup_id': backup_id},
                )
                return error_response("VALIDATION_ERROR", _LEAVE_OUT_ITEM_IDS_MESSAGE, 400)

        result, missing_count, invalid_count = restore_backup_with_counts(
            backup_id, leave_out_item_ids=leave_out_item_ids
        )
        message = f"Restored {result['restored_count']} exercises from '{result['backup_name']}'"
        skipped_count = missing_count + invalid_count
        if skipped_count:
            restored_count = result['restored_count']
            if restored_count == 0:
                message = f"Nothing was restored from '{result['backup_name']}'"
            elif restored_count == 1:
                message = f"Restored 1 exercise from '{result['backup_name']}'"

            reasons = []
            if missing_count:
                reasons.append(f"{missing_count} missing from the catalog")
            if invalid_count:
                reasons.append(f"{invalid_count} with invalid values")
            rows = 'row' if skipped_count == 1 else 'rows'
            message += f". Skipped {skipped_count} {rows} ({', '.join(reasons)})."
            if restored_count == 0:
                # Restore replaces the active program even when no row qualifies.
                message += " Your current plan and workout log were cleared."
        
        return jsonify(success_response(data=result, message=message))
        
    except BackupRestoreRefused as refused:
        # Must stay ahead of the ValueError branch, which answers NOT_FOUND.
        return error_response(
            "VALIDATION_ERROR",
            _restore_refused_message(refused),
            400,
            private_message=True,
            reason="RESTORE_REFUSED",
            rows=refused.rows,
            refused_item_ids=refused.item_ids,
            restorable_count=refused.restorable_count,
        )
    except BackupContentsMissing as missing:
        return error_response(
            "VALIDATION_ERROR",
            _not_restored_opening(missing.backup_name)
            + "The backup has lost its contents and cannot be restored.",
            400,
            private_message=True,
            reason=BACKUP_CONTENTS_MISSING,
        )
    except BackupLeaveOutRefused as refused:
        return error_response(
            "VALIDATION_ERROR",
            _not_restored_opening(refused.backup_name)
            + _LEAVE_OUT_REFUSED_ENDINGS[refused.reason],
            400,
            reason=refused.reason,
        )
    except ValueError as e:
        logger.warning(f"Validation error restoring backup: {e}")
        return validation_error_response(e, "NOT_FOUND", 404)
    except Exception as e:
        logger.exception(f"Error restoring backup {backup_id}")
        return error_response("INTERNAL_ERROR", "Failed to restore backup", 500)


@program_backup_bp.route('/api/backups/<int:backup_id>', methods=['DELETE'])
def api_delete_backup(backup_id: int):
    """
    Delete a backup and all its items.
    
    Args:
        backup_id: The ID of the backup to delete
    
    Returns:
        JSON success response or 404 if not found
    """
    try:
        logger.info(f"Deleting backup {backup_id}")
        
        success = delete_backup(backup_id)
        
        if not success:
            return error_response("NOT_FOUND", f"Backup with id {backup_id} not found", 404)
        
        return jsonify(success_response(message="Backup deleted successfully"))
        
    except Exception as e:
        logger.exception(f"Error deleting backup {backup_id}")
        return error_response("INTERNAL_ERROR", "Failed to delete backup", 500)


@program_backup_bp.route('/api/backups/<int:backup_id>', methods=['PATCH'])
def api_update_backup(backup_id: int):
    """Update the editable metadata for a backup."""
    try:
        data = request.get_json() or {}
        if 'name' not in data and 'note' not in data:
            return error_response("VALIDATION_ERROR", "At least one of 'name' or 'note' must be provided", 400)

        name = data.get('name')
        note = data.get('note')

        try:
            updated = update_backup_metadata(backup_id, name=name, note=note)
        except ValueError as e:
            return validation_error_response(e)

        if updated is None:
            return error_response("NOT_FOUND", f"Backup with id {backup_id} not found", 404)

        return jsonify(success_response(data=updated, message="Backup updated"))
    except Exception:
        logger.exception(f"Error updating backup {backup_id}")
        return error_response("INTERNAL_ERROR", "Failed to update backup", 500)


# Initialize backup tables when blueprint is registered
def init_backup_tables():
    """Initialize backup tables. Called during app startup."""
    try:
        initialize_backup_tables()
        logger.info("Backup tables initialized")
    except Exception as e:
        logger.exception("Failed to initialize backup tables")
