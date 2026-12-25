# BG-Podcast-AI
Automated YouTube Podcast Summary System

## AI मॉडल

Gemini मॉडल क्रम: `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.6-flash`। मुख्य बॉट में `GEMINI_MODEL`, Title Doctor में `GEMINI_MODELS` से बदल सकते हैं। सिर्फ़ podcast की लंबी स्क्रिप्ट: `gemini-3.8-flash` → `gemini-3.6-flash` → `gemini-3.5-flash-lite` (`GEMINI_LONG_MODEL`)।

## Title Doctor

`title-doctor.yml` दिन में 4 बार: 24-72 घंटे पुराने, 50 से कम views वाले public वीडियो का title एक बार बदलता है, 48 घंटे बाद views की रिपोर्ट (200+ सफल)। रिकॉर्ड `title_state.json` में (BG Automation dashboard में दिखता है)। सिर्फ़ सुझाव चाहिए तो repo variable `TITLE_DOCTOR_MODE` = `dry`। `YT_TOKEN` में `youtube` permission चाहिए (`get_token.py`)।

## काम का इतिहास

- 2026-12-24: Title Doctor जोड़ा।
- 2026-12-24: Gemini मॉडल का नया क्रम: `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-3.6-flash`। एक मॉडल सारी keys पर आज़माया जाता है, फिर अगला। नकली API जवाब से जाँचा; असली रन पर जाँच बाकी।
- 2026-12-24: लंबी स्क्रिप्ट के लिए अलग क्रम (3.8 → 3.6 → 3.5-lite), बाकी काम lite क्रम पर। असली रन पर जाँच बाकी।
- 2026-12-25: Title Doctor अब दिन में 4 बार चलता है (IST 05:53, 11:53, 17:53, 23:53)।
- 2026-12-25: Title Doctor और Podcast Auto (Trending) workflow GitHub Actions में बंद (disable) किए। दोबारा चालू: Actions → workflow → Enable workflow।
