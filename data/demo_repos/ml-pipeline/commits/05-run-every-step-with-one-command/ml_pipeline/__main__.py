"""Run every step of the pipeline in order: python -m ml_pipeline"""

from ml_pipeline import evaluate, prepare, train


def main() -> None:
    for step in (prepare, train, evaluate):
        print(f"== {step.__name__}")
        step.main()


if __name__ == "__main__":
    main()
