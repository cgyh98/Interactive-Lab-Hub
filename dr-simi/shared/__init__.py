"""Small helpers shared by the Dr. Simi services: settings from the environment, MQTT, logging.

Services live next to this folder (dr-simi/hands, dr-simi/brain). To import it, put this
at the top of the service's main file, before `from shared ...`:

    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # dr-simi/
"""
