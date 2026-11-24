NOISE_ACTIONS: set[str] = set()


NORM_ACTIONS = {
    # GitHub Actions
    "actions/checkout": "GitHub Actions",
    "actions/setup-node": "GitHub Actions",
    "actions/setup-python": "GitHub Actions",
    "actions/setup-java": "GitHub Actions",
    "actions/setup-go": "GitHub Actions",
    "actions/cache": "GitHub Actions",
    "actions/upload-artifact": "GitHub Actions",
    "actions/download-artifact": "GitHub Actions",
    "actions/github-script": "GitHub Actions",
    "actions/stale": "GitHub Actions",
    "actions/labeler": "GitHub Actions",
    "softprops/action-gh-release": "GitHub Actions",
    "golangci/golangci-lint-action": "GitHub Actions",
    "appleboy/ssh-action": "GitHub Actions",
    # Docker Actions
    "docker/build-push-action": "Docker",
    "docker/login-action": "Docker",
    "docker/setup-buildx-action": "Docker",
    "docker/setup-qemu-action": "Docker",
    "docker/metadata-action": "Docker",
    # Azure Actions
    "azure/webapps-deploy": "Azure",
    "azure/login": "Azure",
    "azure/cli": "Azure",
    "azure/docker-login": "Azure",
    "azure/appservice-build": "Azure",
    "azure/k8s-deploy": "Azure",
    "azure/k8s-set-context": "Azure",
}

