from shop_pulse import __version__


def test_package_exposes_version() -> None:
    # Given the shop_pulse package is installed in the environment
    # When its version attribute is read
    version = __version__

    # Then it reports the current package version
    assert version == "0.1.0"
