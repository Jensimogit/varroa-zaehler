# Counts varroa mites on photos, without internet at run time. The model is AGPL-3.0, see README.
FROM python:3.13-slim
RUN pip install --no-cache-dir "onnxruntime==1.*" "numpy==2.*" "pillow==13.*" "pillow-heif==1.*"
COPY milben.py varrodetector.onnx /app/
COPY bild.py /bild.py
USER 1000:1000
ENTRYPOINT ["python3", "/bild.py"]
