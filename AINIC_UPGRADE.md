# Pollara AI-NIC Host and Firmware Upgrade

This document describes the process to upgrade AI NIC host and firmware images using provided bundles.
The steps below assume access to the jump host and all relevant image tarballs in `/home/amd/ainic_sw/`.

## Version Configuration

Set these variables at the beginning of your upgrade session to match your specific versions:

```bash
# Version variables - update these for your specific upgrade
OLD_VERSION="1.110.1-a-1"
NEW_VERSION="1.117.4-a-14"
PI_IMAGE="naples_salina_a35_ainic.tar"
BASE_DIR="/home/amd/ainic_sw"
```

## Prerequisites

Ensure these are present on the **jump host**:

- `ainic_bundle_${OLD_VERSION}.tar.gz`
- `ainic_bundle_${NEW_VERSION}.tar.gz`
- `${PI_IMAGE}`

Verify each **host** has space in `${BASE_DIR}/` for images and extracts.

---

### 1. Verify NIC Firmware Version

Check that NICs are running the old version before upgrade. Run:

```bash
# Set version variables first
OLD_VERSION="1.110.1-a-1"
NEW_VERSION="1.117.4-a-14"

sudo lspci -d 1dd8:1002 -vvv | grep -i fwv
```

If output does not match `${OLD_VERSION}`, halt upgrade and request a matching bundle.

---

### 2. Distribute Image Bundles

Copy all required images to each host's `${BASE_DIR}/`:

```bash
# Set variables
OLD_VERSION="1.110.1-a-1"
NEW_VERSION="1.117.4-a-14"
PI_IMAGE="naples_salina_a35_ainic.tar"
BASE_DIR="/home/amd/ainic_sw"

# Copy bundles to target host
scp ${BASE_DIR}/ainic_bundle_${OLD_VERSION}.tar.gz ${TARGET_HOST}:${BASE_DIR}/
scp ${BASE_DIR}/ainic_bundle_${NEW_VERSION}.tar.gz ${TARGET_HOST}:${BASE_DIR}/
scp ${BASE_DIR}/${PI_IMAGE} ${TARGET_HOST}:${BASE_DIR}/
```

---

### 3. Extract Bundles and Host Packages

On each host:

```bash
# Set variables
OLD_VERSION="1.110.1-a-1"
NEW_VERSION="1.117.4-a-14"
BASE_DIR="/home/amd/ainic_sw"

# Extract old version bundle
tar -zxvf ${BASE_DIR}/ainic_bundle_${OLD_VERSION}.tar.gz -C ${BASE_DIR}/

# Extract old version host packages
tar -zxvf ${BASE_DIR}/ainic_bundle_${OLD_VERSION}/host_sw_pkg.tar.gz -C ${BASE_DIR}/ainic_bundle_${OLD_VERSION}/

# Extract new version bundle
tar -zxvf ${BASE_DIR}/ainic_bundle_${NEW_VERSION}.tar.gz -C ${BASE_DIR}/

# Extract new version host packages
tar -zxvf ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/host_sw_pkg.tar.gz -C ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/
```

---

### 4. Install Old Version Host Tools

Navigate to the installer directory:

```bash
# Set variables
OLD_VERSION="1.110.1-a-1"
BASE_DIR="/home/amd/ainic_sw"

cd ${BASE_DIR}/ainic_bundle_${OLD_VERSION}/host_sw_pkg/
```

Perform dry run:

```bash
sudo ./install.sh --dryrun
```

If dry run completes or after resolving any prerequisites, proceed with installation:

```bash
sudo ./install.sh -y
```

---

### 5. Validation After Install

Check the host tools and firmware versions:

```bash
# Set variables
OLD_VERSION="1.110.1-a-1"

sudo nicctl -v
sudo nicctl show version host-software
sudo nicctl show version firmware
```

Confirm all match `${OLD_VERSION}`.

---

### 6. Update Firmware to New Version

```bash
# Set variables
NEW_VERSION="1.117.4-a-14"
BASE_DIR="/home/amd/ainic_sw"

cd ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/
sudo nicctl update firmware -i firmware/ainic_fw_salina.tar -l fw_update_to_${NEW_VERSION}.log
sudo nicctl reset card --all
```

*Note: Errors from `nicctl reset card` or `nicctl show card/lif/port` are expected post-reset due to host profile changes. Ignore them until after cold boot.*

---

### 7. Install New Version Host Tools

Navigate to the new installer:

```bash
# Set variables
NEW_VERSION="1.117.4-a-14"
BASE_DIR="/home/amd/ainic_sw"

cd ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/host_sw_pkg/
```

Perform dry run, then install:

```bash
sudo ./install.sh --dryrun
sudo ./install.sh -y
```

---

### 8. Perform Cold Boot

Power cycle the server:

```bash
sudo ipmitool chassis power cycle
```

Wait for host to become fully operational.

---

### 9. Final Version Checks

After reboot, confirm both host tools and card firmware are updated:

```bash
# Set variables
NEW_VERSION="1.117.4-a-14"

sudo nicctl show version firmware
sudo nicctl show version host-software
```

Both should report `${NEW_VERSION}`.

---

### 10. Upgrade to PI Image

Apply PI image upgrade:

```bash
# Set variables
PI_IMAGE="naples_salina_a35_ainic.tar"
NEW_VERSION="1.117.4-a-14"
BASE_DIR="/home/amd/ainic_sw"

cd ${BASE_DIR}/
sudo nicctl update firmware -i ${PI_IMAGE} -l fw_update_to_${NEW_VERSION}_based_pi.log
sudo nicctl reset card --all
```

---

## Notes

- If errors persist after card reset, complete the cold boot before troubleshooting further.
- Always ensure bundle versions match between host tools and card firmware for synchronized operation.
- Update the version variables at the beginning of each section to match your specific upgrade path.

---

This document ensures compliance and minimizes upgrade mishaps across multi-host deployments.
