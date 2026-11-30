# Agent Lens installation defaults

This library chart creates no Kubernetes resources. Its `install: false` default
keeps new Lens workloads disabled when a Helm upgrade uses `--reuse-values` and
the previous parent chart did not define `agent-lens` at all. The operator chart
uses this value in its service dependency conditions.

Keeping this default in a dependency avoids changing the shared workload chart
or the public master-switch/per-service opt-out interface. Upgrade regression
coverage lives in `test-configs/operator-wandb/test-agent-lens-upgrade.py`.
