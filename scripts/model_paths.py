"""Directory naming for per-model result folders."""


def model_dir_name(model_id: str) -> str:
    """Return the directory name used for a model's result files.

    Replaces "/" and ":" with "__" so that names are valid on Linux, macOS
    and Windows (for example, "nvidia/nemotron-3-ultra-550b-a55b:free" becomes
    "nvidia__nemotron-3-ultra-550b-a55b__free").
    """
    return model_id.replace("/", "__").replace(":", "__")
