# Kaithi LLM Model

## Project Goal
Build a Kaithi → Hindi translation model.

## Current Status
Dataset not available yet.

## Architecture Strategy
Foundation Model + Fine Tuning

## Base Model Candidate
- Llama 3.1 8B
- Qwen 3 8B

## Future Dataset Schema

{
  "kaithi": "...",
  "hindi": "..."
}

## Inference Flow

Kaithi Text
    ↓
Tokenizer
    ↓
Foundation Model
    ↓
Translation Head
    ↓
Hindi Text

## API Design

POST /translate

Request:
{
  "text": "..."
}

Response:
{
  "translation": "..."
}



MODULE 1 :

Input:
- JPG
- PNG
- TIFF

Output:
- Kaithi Unicode Text

Base OCR Model:
- TrOCR

Future Fine-Tuning:
- Kaithi manuscript dataset

Inference:
Image → OCR → Kaithi Text

