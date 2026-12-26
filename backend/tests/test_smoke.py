import sylab
from sylab.branding import APP_NAME, APP_TAGLINE
from sylab.settings import Settings


def test_package_exposes_version() -> None:
    assert sylab.__version__ == "0.3.0"


def test_branding_constants_are_single_source_of_truth() -> None:
    assert APP_NAME == "Echo Chamber"
    assert APP_TAGLINE.endswith("?")


def test_no_test_can_load_the_real_env_file() -> None:
    assert Settings.model_config["env_file"] is None
