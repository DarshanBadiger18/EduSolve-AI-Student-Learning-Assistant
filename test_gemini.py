"""Manual Gemini API smoke check. Run with: python test_gemini.py"""

from gemini import answer


if __name__ == "__main__":
    try:
        response = answer(
            [
                {
                    "role": "user",
                    "content": "Hello! Introduce yourself as an AI study assistant.",
                }
            ]
        )
        print("\nEduSolve AI response:\n")
        print(response)
    except RuntimeError as error:
        raise SystemExit(f"Gemini check failed: {error}") from error
