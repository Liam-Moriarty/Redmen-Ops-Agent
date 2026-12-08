from pathlib import Path


def test_vendor_kit_version_is_recorded():
    from redadair_hub_agent import KIT_VERSION

    assert KIT_VERSION == Path("vendor/KIT_VERSION").read_text().strip() == "2026.11.27.1"
