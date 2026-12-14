USE patient_monitor;

-- 1. Check that the demo accounts exist and see Alex's assigned doctor.
SELECT username, display_name, role, assigned_doctor
FROM dbo.users
WHERE username IN ('alex', 'mirjana');

-- 2. Check the limits configured for Alex.
SELECT patient, metric, low AS lower_limit, high AS upper_limit
FROM dbo.settings
WHERE patient = 'alex'
ORDER BY metric;

-- 3. Check Alex's latest readings and any linked doctor follow-ups.
SELECT TOP (20)
    r.id,
    r.metric,
    r.value,
    r.status,
    r.recorded_at,
    m.body AS doctor_follow_up
FROM dbo.readings AS r
LEFT JOIN dbo.messages AS m
    ON m.reading_id = r.id AND m.patient = r.patient
WHERE r.patient = 'alex'
ORDER BY r.id DESC, m.id DESC;