# BG-Podcast-AI
Automated YouTube Podcast Summary System

## Title Doctor

`title-doctor.yml` हर 3 घंटे: 24-72 घंटे पुराने, 50 से कम views वाले public वीडियो का title एक बार बदलता है, 48 घंटे बाद views की रिपोर्ट (200+ सफल)। रिकॉर्ड `title_state.json` में (BG Automation dashboard में दिखता है)। सिर्फ़ सुझाव चाहिए तो repo variable `TITLE_DOCTOR_MODE` = `dry`। `YT_TOKEN` में `youtube` permission चाहिए (`get_token.py`)।

## काम का इतिहास

- 2026-12-24: Title Doctor जोड़ा।
