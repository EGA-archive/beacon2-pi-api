# Re-export the semantic action definitions so callers can import the
# public action types and predefined action groups from this package.
from beacon.auditing.actions.definitions import (
    SemanticAction,
    RESOURCE_ACTIONS,
    FRAMEWORK_ACTIONS,
    SYSTEM_ACTIONS,
)

# Re-export the registry class and the shared registry instance used to look
# up and manage semantic action definitions.
from beacon.auditing.actions.registry import (
    SemanticActionRegistry,
    semantic_action_registry,
)

# Re-export the resolver responsible for matching request activity to
# registered semantic actions.
from beacon.auditing.actions.resolver import (
    SemanticActionResolver,
)


# Explicitly define the names exposed by wildcard imports and treated as this
# package module's public interface.
__all__ = [
    "SemanticAction",
    "RESOURCE_ACTIONS",
    "FRAMEWORK_ACTIONS",
    "SYSTEM_ACTIONS",
    "SemanticActionRegistry",
    "semantic_action_registry",
    "SemanticActionResolver",
]
