# RAP - RDMA Auto-Provisioning Service

This service automatically configures RDMA settings (DCQCN, ACS, and QoS) at system startup.

## Installation

Run the installation script:

```bash
cd /path/to/XAI/POC/node_scripts
sudo ./scripts/networking/rap/install-service.sh
```

This will:
- Make all scripts executable
- Create the systemd service with correct paths
- Enable the service to run at boot

## Service Management

### Start the service manually
```bash
sudo systemctl start rap.service
```

### Check service status
```bash
sudo systemctl status rap.service
```

### Restart the service (re-run all scripts)
```bash
sudo systemctl restart rap.service
```

### View service logs
```bash
sudo journalctl -u rap.service
```

### View recent logs with follow
```bash
sudo journalctl -u rap.service -f
```

### Disable auto-start at boot
```bash
sudo systemctl disable rap.service
```

### Enable auto-start at boot
```bash
sudo systemctl enable rap.service
```

## How It Works

The service executes the following scripts in order:

1. **disable_acs.sh** - Disables ACS on all PCIe devices that support it
2. **qos_config_pfc.sh** - Configures QoS settings including PFC and DSCP priorities
3. **dcqcn_config.sh** - Configures DCQCN parameters on all RDMA devices

The service is configured as:
- **Type: oneshot** - Runs once and exits
- **RemainAfterExit: yes** - Allows systemd to track the service and enable restart
- **Restart: no** - Does not automatically restart on failure
- **After: network-online.target** - Waits for network to be available

## Troubleshooting

If the service fails:

1. Check the service status for error messages:
   ```bash
   sudo systemctl status rap.service
   ```

2. View detailed logs:
   ```bash
   sudo journalctl -u rap.service -n 50 --no-pager
   ```

3. Test individual scripts manually:
   ```bash
   sudo ./scripts/networking/rap/disable_acs.sh
   sudo ./scripts/networking/rap/qos_config_pfc.sh
   sudo ./scripts/networking/rap/dcqcn_config.sh
   ```

4. Verify script permissions:
   ```bash
   ls -l *.sh
   ```

## Uninstallation

To remove the service:

```bash
sudo systemctl stop rap.service
sudo systemctl disable rap.service
sudo rm /etc/systemd/system/rap.service
sudo systemctl daemon-reload
```

