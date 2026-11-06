# --- Deblur Lambda ---------------------------------------------------------
# The function is deployed as a container image because OpenCV and the ONNX
# model are too large and expensive to assemble on every EC2 job.

resource "aws_ecr_repository" "deblur" {
  name                 = "${var.project_name}-deblur"
  image_tag_mutability = "MUTABLE"

  image_scanning_configuration {
    scan_on_push = true
  }
}

data "aws_iam_policy_document" "deblur_lambda_assume" {
  statement {
    effect  = "Allow"
    actions = ["sts:AssumeRole"]

    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "deblur_lambda" {
  name               = "${var.project_name}-deblur-lambda"
  assume_role_policy = data.aws_iam_policy_document.deblur_lambda_assume.json
}

resource "aws_iam_role_policy_attachment" "deblur_lambda_logs" {
  role       = aws_iam_role.deblur_lambda.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole"
}

data "aws_iam_policy_document" "deblur_lambda_access" {
  statement {
    sid    = "DeblurQueueAccess"
    effect = "Allow"
    actions = [
      "sqs:ReceiveMessage",
      "sqs:DeleteMessage",
      "sqs:ChangeMessageVisibility",
      "sqs:GetQueueAttributes",
    ]
    resources = [aws_sqs_queue.deblur.arn]
  }

  statement {
    sid     = "DeblurObjectAccess"
    effect  = "Allow"
    actions = ["s3:GetObject", "s3:PutObject"]
    resources = [
      "${aws_s3_bucket.file_storage.arn}/uploads/*",
      "${aws_s3_bucket.file_storage.arn}/processed/*",
    ]
  }
}

resource "aws_iam_role_policy" "deblur_lambda_access" {
  name   = "${var.project_name}-deblur-lambda-access"
  role   = aws_iam_role.deblur_lambda.id
  policy = data.aws_iam_policy_document.deblur_lambda_access.json
}

# Allows the Lambda service to pull the function image from this repository.
data "aws_iam_policy_document" "deblur_ecr" {
  statement {
    effect = "Allow"
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
    actions = [
      "ecr:BatchGetImage",
      "ecr:GetDownloadUrlForLayer",
      "ecr:BatchCheckLayerAvailability",
    ]
  }
}

resource "aws_ecr_repository_policy" "deblur" {
  repository = aws_ecr_repository.deblur.name
  policy     = data.aws_iam_policy_document.deblur_ecr.json
}

resource "aws_lambda_function" "deblur" {
  function_name = "${var.project_name}-deblur"
  package_type  = "Image"
  image_uri     = "${aws_ecr_repository.deblur.repository_url}:${var.deblur_image_tag}"
  role          = aws_iam_role.deblur_lambda.arn

  # This account currently rejects Lambda memory above 3008 MB.
  memory_size = 3008
  timeout     = 300

  ephemeral_storage {
    size = 2048
  }

  environment {
    variables = {
      S3_BUCKET_NAME       = aws_s3_bucket.file_storage.bucket
      DB_URL               = var.db_url
      DB_SERVICE_KEY       = var.db_service_key
      MAX_DEBLUR_DIMENSION = "2048"
    }
  }

  depends_on = [aws_ecr_repository_policy.deblur]
}

resource "aws_lambda_event_source_mapping" "deblur" {
  event_source_arn = aws_sqs_queue.deblur.arn
  function_name    = aws_lambda_function.deblur.arn
  batch_size       = 1

  function_response_types = ["ReportBatchItemFailures"]
}

output "deblur_repository_url" {
  description = "ECR repository URL for the deblur Lambda image."
  value       = aws_ecr_repository.deblur.repository_url
}

output "deblur_function_name" {
  description = "Name of the deblur Lambda function."
  value       = aws_lambda_function.deblur.function_name
}
