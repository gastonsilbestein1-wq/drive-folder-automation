#!/bin/bash

# Drive Folder Automation Deployment Script
# Deploys the complete serverless system to AWS

set -e

echo "=== Drive Folder Automation Deployment ==="
echo ""

# Check AWS CLI
if ! command -v aws &> /dev/null; then
    echo "❌ AWS CLI not found. Please install AWS CLI first."
    exit 1
fi

# Check AWS credentials
if ! aws sts get-caller-identity &> /dev/null; then
    echo "❌ AWS credentials not configured. Please run 'aws configure' first."
    exit 1
fi

echo "✅ AWS CLI is configured"

# Set default values if not provided
if [ -z "$GOOGLE_DRIVE_FOLDER_ID" ]; then
    GOOGLE_DRIVE_FOLDER_ID="1hCAt1Pzzy993vAohNx3I_vjahfPaghLX"
    echo "⚠️  Using default monitored folder ID: $GOOGLE_DRIVE_FOLDER_ID"
else
    echo "✅ Using provided monitored folder ID: $GOOGLE_DRIVE_FOLDER_ID"
fi

if [ -z "$GOOGLE_TEMPLATES_FOLDER_ID" ]; then
    GOOGLE_TEMPLATES_FOLDER_ID="1uARvJbE8yE9UsManK8NAKY8FvGzYz_fg"
    echo "⚠️  Using default templates folder ID: $GOOGLE_TEMPLATES_FOLDER_ID"
else
    echo "✅ Using provided templates folder ID: $GOOGLE_TEMPLATES_FOLDER_ID"
fi

echo "✅ Parameters configured:"
echo "  - Monitored folder ID: $GOOGLE_DRIVE_FOLDER_ID"
echo "  - Templates folder ID: $GOOGLE_TEMPLATES_FOLDER_ID"
echo ""
echo "🔗 Google Drive Links:"
echo "  - Monitored: https://drive.google.com/drive/folders/$GOOGLE_DRIVE_FOLDER_ID"
echo "  - Templates: https://drive.google.com/drive/folders/$GOOGLE_TEMPLATES_FOLDER_ID"

# Deploy CloudFormation stack
echo "✅ Deploying CloudFormation stack: drive-folder-automation"
echo ""

aws cloudformation deploy \
    --template-file infrastructure/cloudformation.yaml \
    --stack-name drive-folder-automation \
    --parameter-overrides \
        GoogleDriveFolderId="$GOOGLE_DRIVE_FOLDER_ID" \
        GoogleTemplatesFolderId="$GOOGLE_TEMPLATES_FOLDER_ID" \
    --capabilities CAPABILITY_IAM \
    --no-fail-on-empty-changeset

echo ""
echo "✅ Stack deployed successfully!"
echo "✅ Getting stack outputs..."
echo ""

# Get stack outputs
aws cloudformation describe-stacks \
    --stack-name drive-folder-automation \
    --query 'Stacks[0].Outputs' \
    --output table

echo ""
echo ""
echo "✅ Deployment completed! Next steps:"
echo ""
echo "🔧 Configuration:"
echo "  1. Configure Google Drive API credentials (Service Account)"
echo "  2. Set up Google Drive webhooks pointing to Lambda functions"
echo "  3. Upload initial template files to S3 bucket under 'sample/' prefix"
echo ""
echo "🧪 Testing:"
echo "  4. Create a new folder in monitored Drive folder: $GOOGLE_DRIVE_FOLDER_ID"
echo ""
echo "  5. Check CloudWatch Logs for Lambda execution"
echo "  6. Verify template files are copied to the new folder"
echo ""
echo "📁 Folder Structure:"
echo "  - Monitored folder: https://drive.google.com/drive/folders/$GOOGLE_DRIVE_FOLDER_ID"
echo "  - Templates folder: https://drive.google.com/drive/folders/$GOOGLE_TEMPLATES_FOLDER_ID"
echo ""
echo "⚠️  Note: Google Drive API integration requires additional configuration"
echo "⚠️  All AWS resources are auto-configured via CloudFormation references"