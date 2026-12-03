
CREATE SCHEMA IF NOT EXISTS cdm;
CREATE SCHEMA IF NOT EXISTS vocabularies;

GRANT ALL PRIVILEGES ON SCHEMA cdm TO postgres;
GRANT ALL PRIVILEGES ON SCHEMA vocabularies TO postgres;

ALTER DATABASE demo_omop SET search_path TO cdm, vocabularies, public;
