#!/bin/bash
# cstate_control.sh
# Description: Runtime toggle for CPU C-states to test jitter impact.
# Usage: ./cstate_control.sh [restrict|reset|status]

ACTION=$1

if [ -z "$ACTION" ]; then
    echo "Usage: $0 [restrict|reset|status]"
    echo "  restrict : Disable deep C-states (max_cstate=1) - Reduces Jitter"
    echo "  reset    : Enable all C-states (max_cstate=unlimited) - Saves Power"
    echo "  status   : Show current C-state residency"
    exit 1
fi

set_cstate() {
    VAL=$1
    echo "Setting max_cstate to $VAL..."

    # Try processor module
    if [ -f /sys/module/processor/parameters/max_cstate ]; then
        echo $VAL | sudo tee /sys/module/processor/parameters/max_cstate
    fi

    # Try intel_idle (if present)
    if [ -f /sys/module/intel_idle/parameters/max_cstate ]; then
       # For intel_idle, 0 usually means enabled, but strictly we want to limit depth.
       # However, the user request specifically mentioned echoing 1 to intel_idle param as well for restrict.
       # Wait, standard practice for intel_idle is max_cstate=0 to disable driver or specific state index.
       # But user instructions said: echo 1 | sudo tee /sys/module/intel_idle/parameters/max_cstate
       # Let's stick to user instructions for consistency.
       echo $VAL | sudo tee /sys/module/intel_idle/parameters/max_cstate
    fi

    # Try acpi_idle (AMD usually uses processor or acpi_idle)
    if [ -f /sys/module/acpi_idle/parameters/max_cstate ]; then
        echo $VAL | sudo tee /sys/module/acpi_idle/parameters/max_cstate
    fi
}

show_status() {
    echo "--- Current C-State Configuration ---"
    grep . /sys/module/processor/parameters/max_cstate 2>/dev/null

    echo -e "\n--- Live Residency (1s sample) ---"
    if command -v cpupower >/dev/null; then
        sudo cpupower monitor -i 1 -c 0
    else
        echo "cpupower not found. Install linux-tools or linux-cpupower."
    fi
}

case "$ACTION" in
    restrict)
        set_cstate 1
        echo "Deep C-states DISABLED. (Performance Mode)"
        show_status
        ;;
    reset)
        # Using 999 or default null typically resets. User suggested 999.
        set_cstate 999
        echo "Deep C-states ENABLED. (Power Save Mode)"
        show_status
        ;;
    status)
        show_status
        ;;
    *)
        echo "Invalid argument."
        exit 1
        ;;
esac
