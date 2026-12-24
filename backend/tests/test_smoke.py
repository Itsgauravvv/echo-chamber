import sylab
from sylab.branding import APP_NAME, APP_TAGLINE


def test_package_exposes_version() -> None:
    assert sylab.__version__ == "0.1.0"


def test_branding_constants_are_single_source_of_truth() -> None:
    assert APP_NAME == "Echo Chamber"
    assert APP_TAGLINE.endswith("?")
