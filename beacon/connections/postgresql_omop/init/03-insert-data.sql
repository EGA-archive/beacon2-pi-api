
-- ============================================
-- OMOP CDM 5.4 - SYNTHETIC TEST DATA
-- All patients and clinical records are fictional.
-- ============================================

-- 1. PERSON
INSERT INTO cdm.person (
    person_id, gender_concept_id, year_of_birth,
    month_of_birth, day_of_birth,
    race_concept_id, ethnicity_concept_id,
    person_source_value, gender_source_value
)
VALUES
(1, 8507, 1980, 3, 15, 0, 0, 'PAT001', 'Male'),
(2, 8532, 1975, 7, 22, 0, 0, 'PAT002', 'Female'),
(3, 8507, 1990, 11, 5, 0, 0, 'PAT003', 'Male'),
(4, 8532, 1965, 1, 12, 0, 0, 'PAT004', 'Female'),
(5, 8507, 1955, 9, 30, 0, 0, 'PAT005', 'Male');


-- 2. OBSERVATION PERIOD
INSERT INTO cdm.observation_period (
    observation_period_id, person_id,
    observation_period_start_date,
    observation_period_end_date,
    period_type_concept_id
)
VALUES
(1, 1, '2023-01-01', '2025-12-31', 0),
(2, 2, '2023-01-01', '2025-12-31', 0),
(3, 3, '2023-06-01', '2025-12-31', 0),
(4, 4, '2023-01-01', '2025-12-31', 0),
(5, 5, '2023-01-01', '2025-06-30', 0);


-- 3. VISIT OCCURRENCE
INSERT INTO cdm.visit_occurrence (
    visit_occurrence_id, person_id,
    visit_concept_id,
    visit_start_date, visit_end_date,
    visit_type_concept_id
)
VALUES
(1, 1, 9202, '2024-01-15', '2024-01-15', 0),
(2, 1, 9202, '2024-06-20', '2024-06-20', 0),
(3, 2, 9202, '2024-02-10', '2024-02-10', 0),
(4, 2, 9201, '2024-05-01', '2024-05-04', 0),
(5, 3, 9202, '2024-03-12', '2024-03-12', 0),
(6, 4, 9202, '2024-04-18', '2024-04-18', 0),
(7, 5, 9201, '2024-07-01', '2024-07-05', 0),
(8, 5, 9202, '2024-09-10', '2024-09-10', 0);


-- 4. CONDITION OCCURRENCE
INSERT INTO cdm.condition_occurrence (
    condition_occurrence_id, person_id,
    condition_concept_id,
    condition_start_date,
    condition_type_concept_id,
    visit_occurrence_id,
    condition_source_value
)
VALUES
(1, 1, 316866, '2024-01-15', 0, 1, 'Hypertension'),
(2, 1, 432867, '2024-06-20', 0, 2, 'Hyperlipidemia'),
(3, 2, 201826, '2024-02-10', 0, 3, 'Type 2 diabetes'),
(4, 2, 317009, '2024-05-01', 0, 4, 'Asthma'),
(5, 3, 4337367, '2024-03-12', 0, 5, 'Obesity'),
(6, 4, 316866, '2024-04-18', 0, 6, 'Hypertension'),
(7, 4, 201826, '2024-04-18', 0, 6, 'Type 2 diabetes'),
(8, 5, 316866, '2024-07-01', 0, 7, 'Hypertension'),
(9, 5, 432867, '2024-07-01', 0, 7, 'Hyperlipidemia'),
(10, 5, 317009, '2024-09-10', 0, 8, 'Asthma');


-- 5. DRUG EXPOSURE
INSERT INTO cdm.drug_exposure (
    drug_exposure_id, person_id,
    drug_concept_id,
    drug_exposure_start_date,
    drug_exposure_end_date,
    drug_type_concept_id,
    quantity, days_supply,
    visit_occurrence_id,
    drug_source_value
)
VALUES
(1, 1, 1503297, '2024-01-15', '2024-02-14', 0, 30, 30, 1, 'Metformin'),
(2, 1, 1308216, '2024-01-15', '2024-04-14', 0, 90, 90, 1, 'Lisinopril'),
(3, 2, 1503297, '2024-02-10', '2024-05-10', 0, 90, 90, 3, 'Metformin'),
(4, 2, 19019073, '2024-05-01', '2024-05-10', 0, 1, 10, 4, 'Albuterol'),
(5, 3, 83367, '2024-03-12', '2024-06-10', 0, 90, 90, 5, 'Atorvastatin'),
(6, 4, 1308216, '2024-04-18', '2024-07-17', 0, 90, 90, 6, 'Lisinopril'),
(7, 4, 1503297, '2024-04-18', '2024-07-17', 0, 90, 90, 6, 'Metformin'),
(8, 5, 1308216, '2024-07-01', '2024-09-28', 0, 90, 90, 7, 'Lisinopril');


-- 6. MEASUREMENT
INSERT INTO cdm.measurement (
    measurement_id, person_id,
    measurement_concept_id,
    measurement_date,
    measurement_type_concept_id,
    value_as_number,
    unit_concept_id,
    visit_occurrence_id,
    measurement_source_value
)
VALUES
(1, 1, 3004410, '2024-01-15', 0, 6.2, 0, 1, 'HbA1c'),
(2, 1, 0, '2024-01-15', 0, 145, 0, 1, 'Systolic blood pressure'),
(3, 1, 0, '2024-06-20', 0, 138, 0, 2, 'Systolic blood pressure'),
(4, 2, 3004410, '2024-02-10', 0, 8.1, 0, 3, 'HbA1c'),
(5, 2, 0, '2024-02-10', 0, 185, 0, 3, 'Blood glucose'),
(6, 2, 0, '2024-05-01', 0, 98, 0, 4, 'Oxygen saturation'),
(7, 3, 0, '2024-03-12', 0, 220, 0, 5, 'Total cholesterol'),
(8, 3, 0, '2024-03-12', 0, 29.5, 0, 5, 'BMI'),
(9, 4, 3004410, '2024-04-18', 0, 7.4, 0, 6, 'HbA1c'),
(10, 4, 0, '2024-04-18', 0, 155, 0, 6, 'Systolic blood pressure'),
(11, 5, 0, '2024-07-01', 0, 160, 0, 7, 'Systolic blood pressure'),
(12, 5, 0, '2024-09-10', 0, 96, 0, 8, 'Oxygen saturation');


-- 7. OBSERVATION
INSERT INTO cdm.observation (
    observation_id, person_id,
    observation_concept_id,
    observation_date,
    observation_type_concept_id,
    value_as_string,
    observation_source_value
)
VALUES
(1, 1, 0, '2024-01-15', 0, 'Former smoker', 'Smoking status'),
(2, 2, 0, '2024-02-10', 0, 'Non-smoker', 'Smoking status'),
(3, 3, 0, '2024-03-12', 0, 'Physically active', 'Activity level'),
(4, 4, 0, '2024-04-18', 0, 'Family history of diabetes', 'Family history'),
(5, 5, 0, '2024-07-01', 0, 'Former smoker', 'Smoking status');


-- 8. PROCEDURE OCCURRENCE
INSERT INTO cdm.procedure_occurrence (
    procedure_occurrence_id, person_id,
    procedure_concept_id,
    procedure_date,
    procedure_type_concept_id,
    quantity,
    visit_occurrence_id,
    procedure_source_value
)
VALUES
(1, 1, 0, '2024-01-15', 0, 1, 1, 'Blood pressure examination'),
(2, 2, 0, '2024-02-10', 0, 1, 3, 'Blood glucose test'),
(3, 4, 0, '2024-04-18', 0, 1, 6, 'ECG'),
(4, 5, 0, '2024-07-01', 0, 1, 7, 'Chest X-ray');


-- 9. SPECIMEN
INSERT INTO cdm.specimen (
    specimen_id, person_id,
    specimen_concept_id,
    specimen_type_concept_id,
    specimen_date,
    quantity,
    unit_concept_id,
    specimen_source_value
)
VALUES
(1, 1, 0, 0, '2024-01-15', 5, 0, 'Blood'),
(2, 2, 0, 0, '2024-02-10', 5, 0, 'Blood'),
(3, 3, 0, 0, '2024-03-12', 5, 0, 'Blood'),
(4, 4, 0, 0, '2024-04-18', 5, 0, 'Blood'),
(5, 5, 0, 0, '2024-07-01', 5, 0, 'Blood');


-- 10. DEATH
INSERT INTO cdm.death (
    person_id,
    death_date,
    death_type_concept_id,
    cause_concept_id,
    cause_source_value
)
VALUES
(5, '2025-06-30', 0, 0, 'Unknown');
