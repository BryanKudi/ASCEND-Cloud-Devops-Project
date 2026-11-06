FROM python:3.12-slim AS model

RUN pip install --no-cache-dir huggingface_hub
RUN python -c "from huggingface_hub import hf_hub_download; hf_hub_download(repo_id='opencv/deblurring_nafnet', filename='deblurring_nafnet_2025may.onnx', local_dir='/opt/models')"

FROM public.ecr.aws/lambda/python:3.12-x86_64

COPY requirements.txt ${LAMBDA_TASK_ROOT}/
RUN pip install --no-cache-dir --timeout 180 --retries 5 \
    -r ${LAMBDA_TASK_ROOT}/requirements.txt --target ${LAMBDA_TASK_ROOT}

COPY --from=model /opt/models/deblurring_nafnet_2025may.onnx /opt/models/deblurring_nafnet_2025may.onnx
COPY handler.py ${LAMBDA_TASK_ROOT}/

CMD ["handler.handler"]
