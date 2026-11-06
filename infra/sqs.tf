# Dead-letter queue: messages that fail `max_receive_count` times land here
# instead of looping forever. Inspect it to debug poison messages.
resource "aws_sqs_queue" "jobs_dlq" {
  name                      = "${var.project_name}-jobs-dlq"
  message_retention_seconds = 1209600 # 14 days — keep failures around to inspect
}

# Main work queue. The producer (FastAPI) sends here; the worker receives here.
resource "aws_sqs_queue" "jobs" {
  name                       = "${var.project_name}-jobs"
  visibility_timeout_seconds = var.visibility_timeout_seconds
  message_retention_seconds  = 345600 # 4 days
  receive_wait_time_seconds  = 20     # enables long polling by default

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.jobs_dlq.arn
    maxReceiveCount     = var.max_receive_count
  })
}

# Deblur has a separate consumer (Lambda) with a different memory profile.
# Keeping it off the EC2 queue prevents the small worker from claiming a
# deblur message before Lambda can process it.
resource "aws_sqs_queue" "deblur_dlq" {
  name                      = "${var.project_name}-deblur-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "deblur" {
  name                       = "${var.project_name}-deblur"
  visibility_timeout_seconds = 1800
  message_retention_seconds  = 345600

  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.deblur_dlq.arn
    maxReceiveCount     = 3
  })
}
