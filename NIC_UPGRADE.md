# NIC Upgrade

This document describes the process to upgrade AI NIC host and firmware images using provided bundles. The steps below assume access to the jump host and all relevant image tarballs in `/home/amd/ainic_sw/`.

## Prerequisites

- Ensure these are present on the **jump host**:
    - `ainic_bundle_1.110.1-a-1.tar.gz`
    - `ainic_bundle_1.117.4-a-14.tar.gz`
    - `naples_salina_a35_ainic.tar`
- Verify each **host** has space in `/home/amd/ainic_sw/` for images and extracts.

***

### 1. Verify NIC Firmware Version

Check that NICs are running 1.110.1-a-1 before upgrade. Run:

```bash
sudo lspci -d 1dd8:1002 -vvv | grep -i fwv
```

If output does not match `1.110.1-a-1`, halt upgrade and request a matching bundle.

***

### 2. Distribute Image Bundles

Copy all required images to each host's `/home/amd/ainic_sw/`:

```bash
scp /home/amd/ainic_sw/ainic_bundle_1.110.1-a-1.tar.gz <host>:/home/amd/ainic_sw/
scp /home/amd/ainic_sw/ainic_bundle_1.117.4-a-14.tar.gz <host>:/home/amd/ainic_sw/
scp /home/amd/ainic_sw/naples_salina_a35_ainic.tar <host>:/home/amd/ainic_sw/
```


***

### 3. Extract Bundles and Host Packages

On each host:

#### Extract `1.110.1-a-1` image:

```bash
tar -zxvf /home/amd/ainic_sw/ainic_bundle_1.110.1-a-1.tar.gz -C /home/amd/ainic_sw/
```


#### Extract `1.110.1-a-1` host packages:

```bash
tar -zxvf /home/amd/ainic_sw/ainic_bundle_1.110.1-a-1/host_sw_pkg.tar.gz -C /home/amd/ainic_sw/ainic_bundle_1.110.1-a-1/
```


#### Extract `1.117.4-a-14` image:

```bash
tar -zxvf /home/amd/ainic_sw/ainic_bundle_1.117.4-a-14.tar.gz -C /home/amd/ainic_sw/
```


#### Extract `1.117.4-a-14` host packages:

```bash
tar -zxvf /home/amd/ainic_sw/ainic_bundle_1.117.4-a-14/host_sw_pkg.tar.gz -C /home/amd/ainic_sw/ainic_bundle_1.117.4-a-14/
```


***

### 4. Install 1.110.1-a-1 Host Tools

Navigate to the installer directory:

```bash
cd /home/amd/ainic_sw/ainic_bundle_1.110.1-a-1/host_sw_pkg/
```

Perform dry run:

```bash
sudo ./install.sh --dryrun
```

If dry run completes or after resolving any prerequisites, proceed with installation:

```bash
sudo ./install.sh -y
```


***

### 5. Validation After Install

Check the host tools and firmware versions:

```bash
sudo nicctl -v
sudo nicctl show version host-software
sudo nicctl show version firmware
```

Confirm all match `1.110.1-a-1`.

***

### 6. Update Firmware to 1.117.4-a-14

```bash
cd /home/amd/ainic_sw/ainic_bundle_1.117.4-a-14/
sudo nicctl update firmware -i firmware/ainic_fw_salina.tar -l fw_update_to_11174a14.log
sudo nicctl reset card --all
```

*Note: Errors from `nicctl reset card` or `nicctl show card/lif/port` are expected post-reset due to host profile changes. Ignore them until after cold boot.*

***

### 7. Install 1.117.4-a-14 Host Tools

Navigate to the new installer:

```bash
cd /home/amd/ainic_sw/ainic_bundle_1.117.4-a-14/host_sw_pkg/
```

Perform dry run, then install:

```bash
sudo ./install.sh --dryrun
sudo ./install.sh -y
```


***

### 8. Perform Cold Boot

Power cycle the server:

```bash
sudo ipmitool chassis power cycle
```

Wait for host to become fully operational.

***

### 9. Final Version Checks

After reboot, confirm both host tools and card firmware are updated:

```bash
sudo nicctl show version firmware
sudo nicctl show version host-software
```

Both should report `1.117.4-a-14`.

***

### 10. Upgrade to 1.117.4-a-14 Based PI

Apply PI image upgrade:

```bash
cd /home/amd/ainic_sw/
sudo nicctl update firmware -i naples_salina_a35_ainic.tar -l fw_update_to_11174a14_based_pi.log
sudo nicctl reset card --all
```


***

## Notes

- If errors persist after card reset, complete the cold boot before troubleshooting further.
- Always ensure bundle versions match between host tools and card firmware for synchronized operation.

***

This document ensures compliance and minimizes upgrade mishaps across multi-host deployments.


