# Pollara AI-NIC Host and Firmware Upgrade

This document describes the process to upgrade AI NIC host and firmware images using provided bundles.
The steps below assume access to the jump host and all relevant image tarballs in `/opt/amd/`.

## Version Configuration

Set these variables at the beginning of your upgrade session to match your specific versions:

```bash
# Version variables - update these for your specific upgrade
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"
PI_IMAGE="naples_salina_a35_ainic.tar"
BASE_DIR="/opt/amd"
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
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"

sudo lspci -d 1dd8:1002 -vvv | grep -i fwv
```

If output does not match `${OLD_VERSION}`, halt upgrade and request a matching bundle.

---

### 2. Distribute Image Bundles

Copy all required images to each host's `${BASE_DIR}/`:

```bash
# Set variables
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"
PI_IMAGE="naples_salina_a35_ainic.tar"
BASE_DIR="/opt/amd"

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
OLD_VERSION="1.117.1-a-63"
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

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
OLD_VERSION="1.117.1-a-63"
BASE_DIR="/opt/amd"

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
OLD_VERSION="1.117.1-a-63"

sudo nicctl -v
sudo nicctl show version host-software
sudo nicctl show version firmware
```

Confirm all match `${OLD_VERSION}`.

---

### 6. Update Firmware to New Version

```bash
# Set variables
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

cd ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/
sudo nicctl update firmware -i firmware/ainic_fw_salina.tar -l fw_update_to_${NEW_VERSION}.log
sudo nicctl reset card --all
```

_Note: Errors from `nicctl reset card` or `nicctl show card/lif/port` are expected post-reset due to host profile changes. Ignore them until after cold boot._

---

### 7. Install New Version Host Tools

Navigate to the new installer:

```bash
# Set variables
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

cd ${BASE_DIR}/ainic_bundle_${NEW_VERSION}/host_sw_pkg/
```

Perform dry run, then install:

```bash
sudo ./install.sh --dryrun
sudo ./install.sh -y
```

---

### 8. Power Cycle the Server

**⚠️ IMPORTANT: A POWER CYCLE (cold boot) is REQUIRED - DO NOT use `sudo reboot`**

A warm reboot (`sudo reboot` or `reboot`) will NOT properly initialize the new AI-NIC firmware and profile settings. You MUST perform a complete power cycle.

**Why Power Cycle is Required:**

1. **Firmware Initialization**: The AI-NIC firmware must be loaded from scratch during POST (Power-On Self-Test)
2. **PCIe Re-enumeration**: A cold boot forces complete PCIe bus re-enumeration, ensuring the host sees the updated device capabilities
3. **Profile Application**: Card profile changes (e.g., UEC vs RDMA mode) require a full power cycle to take effect
4. **Register Reset**: Warm reboots may leave NIC registers in inconsistent states that only a power cycle can clear
5. **DKMS Module Load**: While DKMS modules reload on warm reboot, the NIC hardware state may not match, causing initialization failures

**Recommended Power Cycle Methods:**

```bash
# Method 1: IPMI (preferred for remote management)
sudo ipmitool chassis power cycle

# Method 2: Redfish API (modern BMCs)
curl -X POST \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  "https://<BMC_IP>/redfish/v1/Systems/1/Actions/ComputerSystem.Reset" \
  -d '{"ResetType": "ForceOff"}'

# Wait 5 minutes allowing the system capacitors to discharge, then power on
sleep 300

curl -X POST \
  -k \
  -u "<BMC_USERNAME>:<BMC_PASSWORD>" \
  -H "Content-Type: application/json" \
  "https://<BMC_IP>/redfish/v1/Systems/1/Actions/ComputerSystem.Reset" \
  -d '{"ResetType": "On"}'

# Method 3: Physical power button (if local access available)
# Press and hold power button for full shutdown, wait 10 seconds, then power on
```

**Wait Time**: Allow 2-3 minutes after power-on for the system to fully boot and initialize all hardware.

---

### 9. Post-Power-Cycle Verification

After the server completes the power cycle and boots successfully, you MUST manually verify that the upgrade was successful. Automated checks may not catch all issues.

**Why Manual Verification is Required:**

1. **Firmware Activation**: The new firmware is only activated after a cold boot - verification before power cycle shows the old firmware still running
2. **Profile Persistence**: Card profile changes may not persist correctly if not verified after power cycle
3. **Version Mismatch Detection**: Host software and firmware versions must match; mismatches indicate incomplete upgrade
4. **Hardware State Validation**: Ensures the NICs are properly recognized and initialized by the OS
5. **Catch Silent Failures**: Some upgrade failures are only visible after boot when the NICs fail to enumerate or show wrong versions

**Verification Steps:**

```bash
# Set your version variable
NEW_VERSION="1.117.5-a-38"

echo "========================================="
echo "AI-NIC Post-Upgrade Verification"
echo "Expected Version: ${NEW_VERSION}"
echo "========================================="

# Step 1: Verify Firmware Version
echo ""
echo "Step 1: Checking Firmware Version..."
sudo nicctl show version firmware

# Expected: All NICs show Firmware-A or Firmware-B with version ${NEW_VERSION}
# FAIL if: Any NIC shows old version or "Unknown"
# Step 2: Verify Host Software Version
echo ""
echo "Step 2: Checking Host Software Version..."
sudo nicctl show version host-software

# Expected: nicctl and IPC driver both show ${NEW_VERSION}
# FAIL if: Versions don't match NEW_VERSION
# Step 3: Verify Card Profile (if UEC mode was set)
echo ""
echo "Step 3: Checking Card Profile..."
sudo nicctl show card profile

# Expected: Shows "pf1_puec" if UEC mode was configured
#           Shows "rdma" if RDMA mode (default)
# FAIL if: Shows unexpected profile or "Unknown"
# Step 4: Verify PCIe Devices Detected
echo ""
echo "Step 4: Checking PCIe Device Detection..."
lspci -d 1dd8:1002 | wc -l

# Expected: Number matches your NIC count (typically 8 for 8-NIC system)
# FAIL if: Fewer NICs detected than expected
# Step 5: Verify RDMA Devices Active
echo ""
echo "Step 5: Checking RDMA Device Status..."
ibstat | grep -E "(CA type|State|Rate)"

# Expected: All devices show "State: Active" and "Rate: 400"
# FAIL if: Any device shows "State: Down" or wrong rate
# Step 6: Verify Port Link Status
echo ""
echo "Step 6: Checking NIC Port Status..."
sudo nicctl show port | grep -E "(NIC|Link status)"

# Expected: All ports show "Link status: UP"
# FAIL if: Any port shows "DOWN"
echo ""
echo "========================================="
echo "Verification Complete"
echo "========================================="
```

**What to Check:**

| Check                | Expected Result                       | Action if Failed                           |
| -------------------- | ------------------------------------- | ------------------------------------------ |
| **Firmware Version** | All NICs: `${NEW_VERSION}`            | Re-run firmware update, power cycle again  |
| **Host Software**    | nicctl & IPC driver: `${NEW_VERSION}` | Re-run host software install               |
| **Card Profile**     | `pf1_puec` (UEC) or `rdma` (RDMA)     | Re-apply profile, power cycle again        |
| **PCIe Enumeration** | All NICs detected                     | Check PCIe errors in `dmesg`, reseat cards |
| **RDMA State**       | All devices `Active`, Rate `400`      | Check cables, run `nic_debug.yaml`         |
| **Port Link Status** | All ports `UP`                        | Check transceivers, cables, switch config  |

**Common Issues After Power Cycle:**

1. **Firmware shows old version**: Firmware update didn't complete - check logs and re-run update
2. **Some NICs missing**: PCIe enumeration issue - check `dmesg` for errors, may need full power-off (not just cycle)
3. **Profile not applied**: Profile update requires firmware in place first - re-apply profile and power cycle
4. **Links don't come UP**: Check switch configuration, transceiver seating, cable connections
5. **Version mismatch between FW and host**: Re-run the installer for host software

**If All Checks Pass**: Proceed to PI image upgrade (if needed) or deployment

---

### 10. Upgrade to PI Image (Optional)

Apply PI image upgrade:

```bash
# Set variables
PI_IMAGE="naples_salina_a35_ainic.tar"
NEW_VERSION="1.117.5-a-38"
BASE_DIR="/opt/amd"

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
