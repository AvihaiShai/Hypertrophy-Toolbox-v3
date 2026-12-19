"""
Consolidated filtering module for exercises.
Single source of truth for all exercise filtering logic.
"""

from utils.database import DatabaseHandler
from utils.exercise_labels import FILTER_VOCABULARIES, ISOLATED, ROLE_FIELDS
from utils.filter_registry import validate_column_name
from utils.logger import get_logger
from typing import Dict, List, Optional, Tuple

logger = get_logger()


SIMPLE_TO_DB_MUSCLE = {
    # Shoulders
    'front-shoulders': ['Front-Shoulder'],
    'middle-shoulders': ['Middle-Shoulder'],
    'rear-shoulders': ['Rear-Shoulder'],

    # Chest
    'chest': ['Chest'],

    # Arms
    'biceps': ['Biceps'],
    'triceps': ['Triceps'],
    'forearms': ['Forearms'],

    # Core
    'abs': ['Abs/Core', 'Rectus Abdominis'],
    'obliques': ['External Obliques'],

    # Back
    'traps': ['Trapezius', 'Upper Traps'],
    'traps-middle': ['Middle-Traps'],
    'lats': ['Latissimus Dorsi'],
    'upper-back': ['Upper Back'],
    'lower-back': ['Lower Back'],

    # Lower Body
    'glutes': ['Gluteus Maximus', 'Hip-Adductors'],
    'quads': ['Quadriceps'],
    'hamstrings': ['Hamstrings'],
    'calves': ['Calves'],
}

# Maps simple muscle keys to advanced isolated muscle values (for Advanced Isolated Muscles filter)
SIMPLE_TO_ADVANCED_ISOLATED = {
    'front-shoulders': ['anterior-deltoid'],
    'middle-shoulders': ['lateral-deltoid'],
    'rear-shoulders': ['posterior-deltoid'],
    'chest': ['upper-pectoralis', 'lower-pectoralis', 'mid-lower-pectoralis',
              'pectoralis-major-clavicular', 'pectoralis-major-sternal-head', 'chest'],
    'biceps': ['long-head-bicep', 'short-head-bicep'],
    'triceps': ['lateral-head-triceps', 'long-head-triceps', 'medial-head-triceps'],
    'forearms': ['wrist-extensors', 'wrist-flexors'],
    'abs': ['upper-abdominals', 'lower-abdominals'],
    'obliques': ['obliques'],
    'traps': ['upper-trapezius', 'lower-trapezius'],
    'traps-middle': ['traps-middle'],
    'lower-back': ['lowerback'],
    'lats': ['lats'],
    'upper-back': ['general-back'],
    'glutes': ['gluteus-maximus', 'gluteus-medius'],
    'quads': ['rectus-femoris', 'outer-quadricep', 'quadriceps', 'inner-thigh', 'inner-quadricep'],
    'hamstrings': ['lateral-hamstrings', 'medial-hamstrings', 'hamstrings'],
    'calves': ['soleus', 'gastrocnemius', 'tibialis'],
}

# Reverse mapping: Advanced/scientific muscle key → Simple parent key
# Generated from SIMPLE_TO_ADVANCED_ISOLATED
ADVANCED_TO_SIMPLE_MUSCLE: dict[str, str] = {}
for simple_key, advanced_keys in SIMPLE_TO_ADVANCED_ISOLATED.items():
    for adv_key in advanced_keys:
        ADVANCED_TO_SIMPLE_MUSCLE[adv_key] = simple_key


def expand_simple_muscle_value(field: str, value: str) -> tuple[list[str], bool]:
    """Keep public picker group tokens distinct from direct catalog lookups."""
    if field == "advanced_isolated_muscles":
        if value in SIMPLE_TO_ADVANCED_ISOLATED:
            return SIMPLE_TO_ADVANCED_ISOLATED[value], True
    elif field in ROLE_FIELDS:
        group = ADVANCED_TO_SIMPLE_MUSCLE.get(value, value)
        if group in SIMPLE_TO_DB_MUSCLE:
            return SIMPLE_TO_DB_MUSCLE[group], True
    return [value], False


def _label_key(field: str, value: str | None) -> str | None:
    label = FILTER_VOCABULARIES[field].find(value) if value else None
    return label.key if label else None


def matching_exercises(
    db: DatabaseHandler, singles: dict[str, str], groups: dict[str, list[str]],
    raw: dict[str, str] | None = None,
) -> list[str]:
    """Use one predicate per selected field, including the isolated association join."""
    raw = raw or {}
    conditions = []
    params: list[str] = []
    if groups:
        db.connection.create_function("exercise_label", 2, _label_key, deterministic=True)
    for field, choices in groups.items():
        if not validate_column_name(field) or field not in FILTER_VOCABULARIES:
            raise ValueError("Invalid catalog filter")
        isolated = FILTER_VOCABULARIES[field] is ISOLATED
        column = "m.muscle" if isolated else field
        keys = [_label_key(field, choice) for choice in choices]
        if field in raw or None in keys:
            predicate = f"{column} COLLATE BINARY = ?"
            params.append(raw.get(field, choices[0]))
        else:
            placeholders = ", ".join("?" for _ in keys)
            predicate = f"exercise_label(?, {column}) IN ({placeholders})"
            params.append(field)
            params.extend(key for key in keys if key is not None)
        if isolated:
            predicate = (
                "EXISTS (SELECT 1 FROM exercise_isolated_muscles m "
                f"WHERE m.exercise_name = exercises.exercise_name AND {predicate})"
            )
        conditions.append(predicate)
    base = "SELECT exercise_name FROM exercises WHERE 1=1"
    if conditions:
        base += " AND " + " AND ".join(conditions)
    query, other_params = FilterPredicates.build_filter_query(singles, base)
    rows = db.fetch_all(query, params + other_params or None)
    return [row["exercise_name"] for row in rows if row.get("exercise_name")]


class FilterPredicates:
    """
    Centralized filtering predicates for exercises.
    Consolidates logic from utils/filters.py and utils/exercise_manager.py.
    """
    
    # Valid filterable fields
    VALID_FILTER_FIELDS = {
        "primary_muscle_group",
        "secondary_muscle_group", 
        "tertiary_muscle_group",
        "advanced_isolated_muscles",
        "force",
        "equipment",
        "mechanic",
        "difficulty",
        "target_muscles",
        "utility",
        "grips",
        "stabilizers",
        "synergists"
    }
    
    # Fields that should use LIKE operator (for partial matching)
    PARTIAL_MATCH_FIELDS = {
        "primary_muscle_group",
        "secondary_muscle_group",
        "tertiary_muscle_group",
        "advanced_isolated_muscles",
        "grips",
        "stabilizers",
        "synergists"
    }
    
    @classmethod
    def build_filter_query(
        cls, 
        filters: Optional[Dict[str, str]] = None,
        base_query: str = "SELECT exercise_name FROM exercises WHERE 1=1"
    ) -> Tuple[str, List[str]]:
        """
        Build a SQL query with filter conditions.
        
        Args:
            filters: Dictionary of filter criteria {field: value}
            base_query: Base SQL query to append conditions to
            
        Returns:
            Tuple of (query_string, params_list)
        """
        query = base_query
        params = []
        
        if not filters:
            query += " ORDER BY exercise_name ASC"
            return query, params
        
        conditions = []
        
        for field, value in filters.items():
            # Validate field
            if field not in cls.VALID_FILTER_FIELDS:
                continue
                
            if not value:  # Skip empty values
                continue
            
            # Special handling for advanced_isolated_muscles - use mapping table
            if field == "advanced_isolated_muscles":
                conditions.append("""
                    EXISTS (
                        SELECT 1
                        FROM exercise_isolated_muscles m
                        WHERE m.exercise_name = exercises.exercise_name
                          AND m.muscle LIKE ?
                    )
                """)
                params.append(f"%{value}%")
            # Use LIKE for partial matching fields, exact match for others
            elif field in cls.PARTIAL_MATCH_FIELDS:
                conditions.append(f"{field} LIKE ?")
                params.append(f"%{value}%")
            else:
                conditions.append(f"LOWER({field}) = LOWER(?)")
                params.append(value)
        
        if conditions:
            query += " AND " + " AND ".join(conditions)
        
        query += " ORDER BY exercise_name ASC"
        
        return query, params
    
    @classmethod
    def filter_exercises(cls, filters: Optional[Dict[str, str]] = None) -> List[str]:
        """
        Filter exercises based on provided criteria.
        
        Args:
            filters: Dictionary containing filter criteria
            
        Returns:
            List of exercise names matching the criteria
        """
        criteria = filters or {}
        groups = {
            k: expand_simple_muscle_value(k, v)[0]
            for k, v in criteria.items() if v and k in FILTER_VOCABULARIES
        }
        singles = {k: v for k, v in criteria.items() if k not in groups}
        try:
            with DatabaseHandler() as db:
                return matching_exercises(db, singles, groups)
        except Exception as e:
            logger.exception("Error filtering exercises: %s", e)
            return []
    
    @classmethod
    def get_exercises(cls, filters: Optional[Dict[str, str]] = None) -> List[str]:
        """
        Fetch exercises from the database, optionally filtered.
        Alias for filter_exercises for backward compatibility.
        
        Args:
            filters: Dictionary containing filter criteria
            
        Returns:
            List of exercise names
        """
        return cls.filter_exercises(filters)
    
    @classmethod
    def validate_filter_field(cls, field: str) -> bool:
        """
        Check if a field is valid for filtering.
        
        Args:
            field: Field name to validate
            
        Returns:
            True if field is valid for filtering
        """
        return field in cls.VALID_FILTER_FIELDS
    
    @classmethod
    def sanitize_filters(cls, filters: Dict[str, str]) -> Dict[str, str]:
        """
        Remove invalid fields from filter dictionary.
        
        Args:
            filters: Raw filter dictionary
            
        Returns:
            Sanitized filter dictionary with only valid fields
        """
        return {
            field: value 
            for field, value in filters.items() 
            if field in cls.VALID_FILTER_FIELDS and value
        }


# Convenience functions for backward compatibility
def filter_exercises(filters: Optional[Dict[str, str]] = None) -> List[str]:
    """Filter exercises based on provided criteria."""
    return FilterPredicates.filter_exercises(filters)


def get_exercises(filters: Optional[Dict[str, str]] = None) -> List[str]:
    """Fetch exercises from the database, optionally filtered."""
    return FilterPredicates.get_exercises(filters)


def build_filter_query(
    filters: Optional[Dict[str, str]] = None,
    base_query: str = "SELECT exercise_name FROM exercises WHERE 1=1"
) -> Tuple[str, List[str]]:
    """Build a SQL query with filter conditions."""
    return FilterPredicates.build_filter_query(filters, base_query)
