const warnings = {
    ok: { label: 'OK', tooltip: 'Session volume within productive limits' },
    borderline: { label: 'Borderline', tooltip: 'Approaching productive limits' },
    excessive: { label: 'Excessive', tooltip: 'May exceed productive stimulus' },
    no_data: { label: 'No Sessions', tooltip: 'No logged sessions for this routine and muscle in the selected date range' },
};

export function getSessionWarningBadge(warningLevel, effectivePerSession) {
    const level = effectivePerSession != null && Object.hasOwn(warnings, warningLevel) ? warningLevel : 'no_data';
    const warning = warnings[level];
    return {
        level,
        label: warning.label,
        tooltip: warningLevel === 'no_data' || effectivePerSession == null ? warning.tooltip :
            `${warning.tooltip} (${effectivePerSession.toFixed(1)} effective sets/session)`,
    };
}
