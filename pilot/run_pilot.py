"""
Pilot Study

Runs with the most-used model in the ranking (first entry in models.yaml).
Uses 3 specifications, one from each source project in the corpus:
  - Spring XD
  - Hyperledger Fabric
  - Mule

Goals:
  - Check conformance with the JSON schemas
  - Check for refusals or off-topic responses
  - Assess the plausibility of the returned values
  - Validate the recording instruments

Pilot data is NOT included in the main analysis.
The 3 specifications MAY be part of the main experiment,
but they are run again after the instruments are frozen.
"""

import sys
import json
import yaml
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))

from openrouter_client import load_models, call_model, extract_content, parse_json_response
from prompt_builder import build_estimation_prompt, build_conversion_prompt

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_DIR.mkdir(exist_ok=True)

# IDs of the 3 pilot specifications (one per source project)
PILOT_SPEC_IDS = [
    "spring-xd-001",       # Spring XD
    "hyperledger-001",     # Hyperledger Fabric
    "mule-001",            # Mule
]

TREATMENTS = ["WH", "WD"]


def load_spec(spec_id: str) -> str:
    specs_path = Path(__file__).parent.parent / "data" / "specifications" / f"{spec_id}.txt"
    return specs_path.read_text()


def run_single(model_id: str, provider: str, spec_id: str, treatment: str) -> dict:
    spec_text = load_spec(spec_id)
    estimation_prompt = build_estimation_prompt(spec_text, treatment)

    messages = [{"role": "user", "content": estimation_prompt}]
    raw_estimation = call_model(model_id, provider, messages)
    estimation_content = extract_content(raw_estimation)
    estimation_json = parse_json_response(estimation_content)

    result = {
        "model_id": model_id,
        "spec_id": spec_id,
        "treatment": treatment,
        "estimation_raw": estimation_content,
        "estimation": estimation_json,
        "usage": raw_estimation.get("usage"),
    }

    # For T_WD: obtain the conversion factor C_im in the same session
    if treatment == "WD":
        messages.append({"role": "assistant", "content": estimation_content})
        messages.append({"role": "user", "content": build_conversion_prompt()})

        raw_conversion = call_model(model_id, provider, messages)
        conversion_content = extract_content(raw_conversion)
        conversion_json = parse_json_response(conversion_content)

        result["conversion_raw"] = conversion_content
        result["conversion"] = conversion_json

    return result


def main():
    models = load_models()
    if not models:
        print("No models configured in config/models.yaml")
        return

    # The pilot uses only the first model in the ranking
    pilot_model = models[0]
    model_id = pilot_model["id"]
    provider = pilot_model["provider"]
    print(f"Pilot model: {pilot_model['name']} ({model_id})")

    all_results = []
    for spec_id in PILOT_SPEC_IDS:
        for treatment in TREATMENTS:
            print(f"  spec={spec_id} treatment={treatment} ... ", end="", flush=True)
            try:
                result = run_single(model_id, provider, spec_id, treatment)
                all_results.append(result)
                print("OK")
            except Exception as e:
                print(f"ERROR: {e}")

    output_path = RESULTS_DIR / "pilot_results.json"
    with open(output_path, "w") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    main()
