"""Optional LoRA fine-tune entry point.

This demo does not download a model and does not invent a training loss.
Install the packages in backend/requirements-ml.txt and add a real dataset
before using a GPU trainer such as Unsloth.
"""


def main() -> None:
    print("LoRA training was not started.")
    print("Mock mode is the supported laptop demo. No checkpoint was downloaded and no loss was invented.")
    raise SystemExit(0)


if __name__ == "__main__":
    main()
