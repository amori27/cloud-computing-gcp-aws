# Cloud Computing: GCP & AWS

Terraform templates and Python deployment scripts for multi-cloud infrastructure — VPC networking, compute (GKE/EKS), object storage (Cloud Storage/S3), and serverless functions.

## Usage

```bash
cd terraform/gcp
terraform init
terraform plan -var environment=dev -var project_id=<your-project-id> -out=tfplan
terraform apply tfplan
```

```python
from src.deployer import CloudDeployer
deployer = CloudDeployer(provider="aws")
deployer.deploy_infrastructure("dev")
```

## Structure

```
terraform/
├── gcp/         # GCP Terraform templates
└── aws/         # AWS Terraform templates
src/
├── deployer.py  # Deployment automation
└── utils.py     # Cloud utilities
```

## License

MIT
