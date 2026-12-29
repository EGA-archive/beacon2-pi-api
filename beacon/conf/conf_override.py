
import os
import datetime

import beacon.conf.conf_default as _defaults


class Config:
    pass


config = Config()


def apply_config(module):
    for key in dir(module):
        if not key.startswith("_"):
            setattr(config, key, getattr(module, key))


# Load defaults.
apply_config(_defaults)


# Load user configuration, if present.
try:
    import beacon.conf.conf as _userconf
    apply_config(_userconf)
except ImportError as e:
    print(
        'ERROR - {}Z - Failed to load: {}'.format(
            datetime.datetime.now(
                datetime.timezone.utc
            ).strftime('%Y-%m-%dT%H:%M:%S.%f')[:-3],
            e,
        ),
        flush=True,
    )


# Load CI-specific configuration last, if requested.
if os.getenv("BEACON_TEST_CONFIG", "").lower() in ("true", "1", "yes"):
    import beacon.conf.conf_test as _testconf
    apply_config(_testconf)
