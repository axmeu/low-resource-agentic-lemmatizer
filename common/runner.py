import builtins
import importlib.util
import json
import sys


def main():
    rules_path, forms_path = sys.argv[1], sys.argv[2]
    if len(sys.argv) > 3:
        with open(sys.argv[3], encoding="utf-8") as handle:
            for name, value in json.load(handle).items():
                setattr(builtins, name, value)
                setattr(sys.modules[__name__], name, value)
    spec = importlib.util.spec_from_file_location("rules", rules_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with open(forms_path, encoding="utf-8") as handle:
        forms = json.load(handle)
    predictions = []
    for form in forms:
        try:
            predictions.append(str(module.lemmatize(form)))
        except Exception:
            predictions.append(form)
    print(json.dumps(predictions))


if __name__ == "__main__":
    main()
