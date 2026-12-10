import asyncio

from gateway.live_service import LiveService


def test_missing_band_is_shown_as_an_error_not_a_server_exit():
    # record_ble raises SystemExit when it cannot find a band. Inside the server
    # that must become a message in the app, not stop the whole process.
    async def band_not_found():
        raise SystemExit("arm-0 not found. Is the band on and not connected elsewhere?")

    service = LiveService()
    asyncio.run(service._guard(band_not_found()))
    assert "arm-0 not found" in service.error
