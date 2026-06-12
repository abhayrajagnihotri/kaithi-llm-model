# Kaithi to Hindi AI Translation

An AI-powered system that converts Kaithi script documents into Hindi text using OCR and Large Language Models (LLMs).

## Project Overview

The project consists of:

1. OCR Pipeline for extracting Kaithi text from images and scanned documents.
2. Translation Pipeline for converting Kaithi text into Hindi.
3. API Layer for serving predictions.
4. Frontend Interface for document upload and translation.

## Tech Stack

### Core Language

* Python 3.11 (recommended)

### Machine Learning

* PyTorch
* Transformers
* Datasets
* PEFT (LoRA Fine-Tuning)
* Accelerate

### OCR

* TrOCR
* PaddleOCR (optional)

### Backend

* FastAPI
* Uvicorn

### Data Processing

* Pandas
* NumPy

### Development

* Jupyter Notebook
* VS Code
* Git

## Project Structure

```text
kaithi_hindi_ai/

├── datasets/
├── docs/
├── models/
├── notebooks/
├── src/
│   ├── api/
│   ├── ocr/
│   ├── training/
│   └── translation/
├── requirements.txt
└── README.md
```

## Environment Setup

### Create Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### Upgrade Pip

```bash
pip install --upgrade pip
```

### Install Dependencies

```bash
pip install -r requirements.txt
```

## Running Jupyter

```bash
jupyter notebook
```

## Development Workflow

1. Collect Kaithi-Hindi dataset.
2. Experiment in Jupyter notebooks.
3. Move validated code into src/.
4. Train OCR and Translation models.
5. Build API endpoints.
6. Integrate frontend.
7. Deploy models for inference.

## Recommended Hardware

### Development

* 16 GB RAM minimum
* Apple Silicon Mac or Linux workstation

### Training

* NVIDIA RTX 4090
* NVIDIA A100
* RunPod GPU instances

## Future Components

* Kaithi OCR Fine-Tuning
* Hindi Translation Fine-Tuning
* PDF Processing
* Batch Translation
* Model Evaluation Dashboard

## License

MIT License
