from beacon.auditing.actions.definitions import (
    SemanticAction,
    RESOURCE_ACTIONS,
    FRAMEWORK_ACTIONS,
    SYSTEM_ACTIONS,
)


class SemanticActionRegistry:
    # Central lookup table for the semantic actions recognised by the audit
    # system. It combines the predefined action groups and allows additional
    # actions to be registered at runtime.

    def __init__(self):
        # Store action names as keys and their SemanticAction definitions
        # as values.
        self._actions = {}

        # Load the built-in action definitions. Updating in this order means
        # a later group would replace an earlier entry with the same key.
        self._actions.update(RESOURCE_ACTIONS)
        self._actions.update(FRAMEWORK_ACTIONS)
        self._actions.update(SYSTEM_ACTIONS)

    def get(self, name):
        # Return the definition associated with the requested name.
        # dict.get() returns None when the name is not registered.
        return self._actions.get(name)

    def register(self, name, action):
        # Ensure that only SemanticAction objects can be added to the registry.
        if not isinstance(action, SemanticAction):
            raise TypeError(
                "Registered actions must be SemanticAction instances"
            )

        # Prevent an existing action definition from being silently replaced.
        if name in self._actions:
            raise ValueError(
                f"Semantic action already registered: {name}"
            )

        # Require a non-empty string as the registry key.
        if not isinstance(name, str) or not name:
            raise ValueError(
                "Semantic action registry name must be a non-empty string"
            )

        # Add the validated name and action definition to the registry.
        self._actions[name] = action

    def contains(self, name):
        # Report whether an action with this name is currently registered.
        return name in self._actions

    def all(self):
        # Return a shallow copy so callers can inspect the registry without
        # directly modifying the internal dictionary.
        return dict(self._actions)


# Create the shared registry instance used by the auditing components.
semantic_action_registry = SemanticActionRegistry()
