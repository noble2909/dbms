import json
import urllib.request
import urllib.error
from config import Config

def get_car_production_info(car_id: int) -> dict:
    """
    Inter-service HTTP client to fetch a car's current production section
    and status from the Production Service.
    """
    url = f"{Config.PRODUCTION_SERVICE_URL.rstrip('/')}/cars/{car_id}"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "OrderAlertsService/1.0", "Accept": "application/json"}
    )

    try:
        with urllib.request.urlopen(req, timeout=3.0) as response:
            if response.status == 200:
                raw_data = response.read().decode("utf-8")
                car_data = json.loads(raw_data)

                car_status = car_data.get("Status", "unknown")
                progress_list = car_data.get("progress", [])

                # Find the earliest incomplete section (the active stage)
                active_stage = None
                for stage in progress_list:
                    if stage.get("Completion_Status") != "completed":
                        active_stage = stage
                        break

                if active_stage:
                    current_sec_id = active_stage.get("Section_ID")
                    current_sec_name = active_stage.get("Section_Name")
                elif car_status == "completed":
                    current_sec_id = None
                    current_sec_name = "Production Completed / Final Inspection Passed"
                elif len(progress_list) > 0:
                    current_sec_id = progress_list[-1].get("Section_ID")
                    current_sec_name = progress_list[-1].get("Section_Name")
                else:
                    current_sec_id = None
                    current_sec_name = "Not Started / Unassigned"

                return {
                    "car_id": car_id,
                    "car_status": car_status,
                    "current_section_id": current_sec_id,
                    "current_section_name": current_sec_name,
                    "service_status": "connected"
                }

    except urllib.error.HTTPError as http_err:
        if http_err.code == 404:
            return {
                "car_id": car_id,
                "car_status": "unknown",
                "current_section_id": None,
                "current_section_name": "Unknown (Car ID not registered in Production Service)",
                "service_status": "connected",
                "detail": f"HTTP {http_err.code}: Car not found"
            }
        return {
            "car_id": car_id,
            "car_status": "unknown",
            "current_section_id": None,
            "current_section_name": "Unavailable (Production Service Error)",
            "service_status": "error",
            "detail": f"HTTP {http_err.code}: {http_err.reason}"
        }

    except urllib.error.URLError as url_err:
        return {
            "car_id": car_id,
            "car_status": "unknown",
            "current_section_id": None,
            "current_section_name": "Unavailable (Production Service unreachable)",
            "service_status": "disconnected",
            "detail": str(url_err.reason)
        }

    except Exception as exc:
        return {
            "car_id": car_id,
            "car_status": "unknown",
            "current_section_id": None,
            "current_section_name": "Unavailable",
            "service_status": "error",
            "detail": str(exc)
        }
