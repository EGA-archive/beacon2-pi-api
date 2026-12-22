from dataclasses import dataclass


# Immutable description of one semantic operation recorded by the
# auditing system. Each instance identifies the action, its resource,
# a human-readable explanation, and the category used for classification.
@dataclass(frozen=True)
class SemanticAction:

    # Stable semantic identifier for the operation.
    action: str

    # Resource or subsystem on which the operation acts.
    resource_type: str

    # Human-readable description suitable for audit records and reports.
    description: str

    # Broad category used to group or classify the operation.
    category: str


# ---------------------------------------------------------
# DATA RESOURCE ACTIONS
# ---------------------------------------------------------
# Maps Beacon resource endpoint names to their semantic query actions.
# These entries classify requests for data resources as data access.
RESOURCE_ACTIONS = {

    # Analysis records.
    "analyses": SemanticAction(
        "analysis.query",
        "analysis",
        "Query analyses",
        "data_access"
    ),

    # Biosample records.
    "biosamples": SemanticAction(
        "biosample.query",
        "biosample",
        "Query biosamples",
        "data_access"
    ),

    # Cohort records.
    "cohorts": SemanticAction(
        "cohort.query",
        "cohort",
        "Query cohorts",
        "data_access"
    ),

    # Individual records.
    "individuals": SemanticAction(
        "individual.query",
        "individual",
        "Query individuals",
        "data_access"
    ),

    # Genomic variant records.
    "g_variants": SemanticAction(
        "genomic_variant.query",
        "genomic_variant",
        "Query genomic variants",
        "data_access"
    ),

    # Run records.
    "runs": SemanticAction(
        "run.query",
        "run",
        "Query runs",
        "data_access"
    ),

    # Dataset records.
    "datasets": SemanticAction(
        "dataset.query",
        "dataset",
        "Query datasets",
        "data_access"
    ),

    # Patient records.
    "patients": SemanticAction(
        "patient.query",
        "patient",
        "Query patients",
        "data_access"
    ),

    # Collection records.
    "collections": SemanticAction(
        "collection.query",
        "collection",
        "Query collections",
        "data_access"
    ),
}


# ---------------------------------------------------------
# FRAMEWORK ACTIONS
# ---------------------------------------------------------
# Maps framework-level routes and metadata endpoints to the semantic
# actions used to describe service and configuration requests.
FRAMEWORK_ACTIONS = {

    # Empty route and the "info" alias both identify service information.
    "": SemanticAction(
        "service.info",
        "service",
        "Retrieve service information",
        "system"
    ),

    "info": SemanticAction(
        "service.info",
        "service",
        "Retrieve service information",
        "system"
    ),

    # Lists the entry types supported by the Beacon service.
    "entry_types": SemanticAction(
        "metadata.entry_types.list",
        "metadata",
        "List available entry types",
        "configuration"
    ),

    # Alternate route name for retrieving service information.
    "service-info": SemanticAction(
        "service.info",
        "service",
        "Retrieve service information",
        "system"
    ),

    # Exposes the service configuration.
    "configuration": SemanticAction(
        "configuration.view",
        "configuration",
        "Retrieve service configuration",
        "configuration"
    ),

    # Exposes the Beacon map metadata.
    "map": SemanticAction(
        "metadata.map.view",
        "metadata",
        "Retrieve Beacon map",
        "configuration"
    ),

    # Lists the terms available for filtering.
    "filtering_terms": SemanticAction(
        "metadata.filtering_terms.list",
        "metadata",
        "Retrieve filtering terms",
        "configuration"
    ),

    # Identifies the service health-check operation.
    "health": SemanticAction(
        "system.health.check",
        "system",
        "Check service health",
        "health"
    ),
}


# ---------------------------------------------------------
# INTERNAL SYSTEM ACTIONS
# ---------------------------------------------------------
# Defines semantic actions for internal events that may occur while
# handling requests, accessing data, processing responses, and auditing.
SYSTEM_ACTIONS = {

    # Authentication
    # Records successful and unsuccessful authentication outcomes.

    "authentication.success": SemanticAction(
        "authentication.success",
        "authentication",
        "Authentication succeeded",
        "authentication"
    ),

    "authentication.failed": SemanticAction(
        "authentication.failed",
        "authentication",
        "Authentication failed",
        "authentication"
    ),

    # Authorization
    # Records authorization evaluation and its resulting decision.

    "authorization.evaluate": SemanticAction(
        "authorization.evaluate",
        "authorization",
        "Authorization evaluated",
        "authorization"
    ),

    "authorization.granted": SemanticAction(
        "authorization.granted",
        "authorization",
        "Authorization granted",
        "authorization"
    ),

    "authorization.denied": SemanticAction(
        "authorization.denied",
        "authorization",
        "Authorization denied",
        "authorization"
    ),

    # Query budget
    # Describes evaluation of query budgets and whether a query is accepted.

    "budget.evaluate": SemanticAction(
        "budget.evaluate",
        "budget",
        "Query budget evaluated",
        "budget"
    ),

    "budget.accepted": SemanticAction(
        "budget.accepted",
        "budget",
        "Query budget accepted",
        "budget"
    ),

    "budget.rejected": SemanticAction(
        "budget.rejected",
        "budget",
        "Query budget rejected",
        "budget"
    ),

    # Database
    # Describes database connection selection, health checks, and operations.

    "database.connection.select": SemanticAction(
        "database.connection.select",
        "database",
        "Database connection selected",
        "database"
    ),

    "database.health.check": SemanticAction(
        "database.health.check",
        "database",
        "Database health checked",
        "health"
    ),

    "database.operation": SemanticAction(
        "database.operation",
        "database",
        "Database operation executed",
        "database"
    ),

    # Response processing
    # Identifies validation and serialization steps performed on responses.

    "response.validate": SemanticAction(
        "response.validate",
        "response",
        "Response validation performed",
        "system"
    ),

    "response.serialize": SemanticAction(
        "response.serialize",
        "response",
        "Response serialization performed",
        "system"
    ),

    # Audit processing
    # Identifies persistence and integrity verification of audit records.

    "audit.persist": SemanticAction(
        "audit.persist",
        "audit",
        "Audit record persisted",
        "administration"
    ),

    "audit.integrity.verify": SemanticAction(
        "audit.integrity.verify",
        "audit",
        "Audit integrity verified",
        "administration"
    ),
}
