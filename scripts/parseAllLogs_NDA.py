#!/usr/bin/env python3
# Copyright (C) 2025 Advanced Micro Devices, Inc.
# All rights reserved.

# To use this script, ADDC must be installed.  It is available from AMD under NDA.

import argparse
import datetime
import gzip
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import zipfile

from addc_cdump_analyzer import cdump_analyzer

# --------------------------------------------------------------------
# Setup argument parsing for optional verbose mode
# --------------------------------------------------------------------
parser = argparse.ArgumentParser(
    description="Examines the AllLogs .tar.xz file for errors creating a single report log"
)
parser.add_argument(
    "results_directory",
    help="Directory where the concatenated error log will be stored, required",
)
parser.add_argument(
    "file_name_all_logs_tar_xz",
    help="Name of the AllLogs .tar.xz file to be processed, required",
)
parser.add_argument(
    "--verbose",
    action="store_true",
    help="Enable verbose output for Redfish log and CPERs",
)
args = parser.parse_args()
VERBOSE = args.verbose
log_folder = args.results_directory
file_name_all_logs = args.file_name_all_logs_tar_xz


class Tee(object):
    """
    Class to Tee all output in to the file name provided when instantiating Tee.
    No other action is required.

    TODO: add standard error output to catch ADDC verbose output in the log
    """

    def __init__(self, filename):
        self.file = open(filename, "w")
        self.stdout = sys.stdout
        sys.stdout = self

    def __del__(self):
        sys.stdout = self.stdout
        self.file.close()

    def write(self, data):
        self.file.write(data)
        self.stdout.write(data)

    def flush(self):
        self.file.flush()
        self.stdout.flush()


def log(message):
    """
    Logs a message with a timestamp.

    Args:
        message (str): The message to log.
    """
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{timestamp}: {message}")


def error_script(message):
    """
    Logs an error message, sends an email notification, and exits.

    Args:
        message (str): The error message.
    """
    log(f"Script failure: {message}")
    sys.exit(2)


def error_device(message):
    """
    Logs a device error message, sends an email notification, and exits.

    Args:
        message (str): The device error message.
    """
    log(f"Device failure: {message}")
    sys.exit(1)


def warning_script(message):
    """
    Logs a script warning message and sends an email notification.

    Args:
        message (str): The warning message.
    """
    log(f"Script warning: {message}")


def warning_device(message):
    """
    Logs a device warning message and sends an email notification.

    Args:
        message (str): The warning message.
    """
    log(f"Device warning: {message}")


def find_SA(eType, eCat):
    global line_flag
    line_flag = 1
    global errorFound
    errorFound = errorFound + 1
    print("Error Type: " + eType)
    print("Error Category: " + eCat)


def sort_REDFISH(eType, eCat):
    if "ActivateFailed" in eCat:
        if "IFWI" in eType:
            find_SA("IFWI", eCat)
        if "Retimer" in eType:
            find_SA("Retimer", eCat)
        if "RM" in eType:
            find_SA("RM", eCat)
        if "UBB_FPGA" in eType:
            find_SA("UBB_FPGA", eCat)
        if "VR" in eType:
            find_SA("VR", eCat)
    elif "ApplyFailed" in eCat:
        if "APCFG" in eType:
            find_SA("APCFG", eCat)
        if "BundleAHDR" in eType:
            find_SA("BundleAHDR", eCat)
        elif "Bundle" in eType:
            find_SA("Bundle' failed", eCat)
        if "ERoT" in eType:
            find_SA("ERoT", eCat)
        if "IFWI" in eType:
            find_SA("IFWI", eCat)
        if "Retimer Secure" in eType:
            find_SA("Retimer Secure", eCat)
        elif "Retimer" in eType:
            find_SA("Retimer' failed", eCat)
        if "RM" in eType:
            find_SA("RM", eCat)
        if "SMC_FPGA" in eType:
            find_SA("SMC_FPGA", eCat)
        elif "SMC" in eType:
            find_SA("SMC' failed", eCat)
        if "UBB_FPGA" in eType:
            find_SA("UBB_FPGA", eCat)
        if "VR" in eType:
            find_SA("VR", eCat)
    elif "AutoFWCopyFailure" in eCat:
        if "FW" in eType:
            find_SA("FW", eCat)
    elif "AutomaticRecoveryFailureCritical" in eCat:
        if "unexpected" in eType:
            find_SA("unexpected", eCat)
    elif "AutomaticRecoveryTriggered" in eCat:
        if "ERoT" in eType:
            find_SA("ERoT", eCat)
        if "IFWI" in eType:
            find_SA("IFWI", eCat)
        if "Retimer" in eType:
            find_SA("Retimer", eCat)
        if "RM" in eType:
            find_SA("RM", eCat)
        if "UBB_FPGA" in eType:
            find_SA("UBB_FPGA", eCat)
        if "VR" in eType:
            find_SA("VR", eCat)
    elif "BootFailure" in eCat:
        if "RoT" in eType:
            find_SA("ERoT", eCat)
        if "UBB_FPGA" in eType:
            find_SA("UBB_FPGA", eCat)
        if "Halt" in eType:
            find_SA("Halt", eCat)
        if "Secure" in eType:
            find_SA("Secure", eCat)
    elif "BundleCheckFailure" in eCat:
        if "check" in eType:
            find_SA("check", eCat)
    elif "FirmwareUpdateFailed" in eCat:
        if "APCFG" in eType:
            find_SA("APCFG", eCat)
        if "BundleAHDR" in eType:
            find_SA("BundleAHDR", eCat)
        elif "Bundle" in eType:
            find_SA("Bundle' failed", eCat)
        if "ERoT" in eType:
            find_SA("ERoT", eCat)
        if "IFWI" in eType:
            find_SA("IFWI", eCat)
        if "Retimer Secure" in eType:
            find_SA("Retimer Secure", eCat)
        elif "Retimer" in eType:
            find_SA("Retimer' failed", eCat)
        if "RM_" in eType:
            find_SA("RM_", eCat)
        elif "RM" in eType:
            find_SA("RM", eCat)
        if "SMC_FPGA" in eType:
            find_SA("SMC_FPGA", eCat)
        elif "SMC" in eType:
            find_SA("SMC' failed", eCat)
        if "UBB_FPGA" in eType:
            find_SA("UBB_FPGA", eCat)
        if "VR" in eType:
            find_SA("VR", eCat)
    elif "GPUTriggerCTF" in eCat:
        if "CTF" in eType:
            find_SA("CTF", eCat)
    elif "LogAlmostFull" in eCat:
        if "full" in eType:
            find_SA("full", eCat)
    elif "LogFull" in eCat:
        if "full" in eType:
            find_SA("full", eCat)
    elif "PowerSequenceUnexpected" in eCat:
        if "expected" in eType:
            find_SA("expected", eCat)
    # this covers reading upper lower caution fatal etc sensors AND PGOOD
    if "VR_VOLTAGE" in eType:
        if "UBB_FPGA_" in eType:
            find_SA("UBB_XXXX_VOLTAGE", eCat)
        elif "RETIMER" in eType:
            find_SA("RETIMER_XXXX_VOLTAGE", eCat)
        elif "3V3" in eType:
            find_SA(eType, eCat)
        else:
            find_SA("OAM_0..7_XXXX_VOLTAGE", eCat)
    elif "VR_CURRENT" in eType:
        if "UBB_FPGA_" in eType:
            find_SA("UBB_XXXX_CURRENT", eCat)
        elif "RETIMER" in eType:
            find_SA("RETIMER_XXXX_CURRENT", eCat)
        elif "3V3" in eType:
            find_SA(eType, eCat)
        else:
            find_SA("OAM_0..7_XXXX_CURRENT", eCat)
    elif "VR_TEMP" in eType:
        if "UBB_FPGA_" in eType:
            find_SA("UBB_XXXX_TEMP", eCat)
        elif "RETIMER" in eType:
            find_SA("RETIMER_XXXX_TEMP", eCat)
        elif "3V3" in eType:
            find_SA(eType, eCat)
        else:
            find_SA("OAM_0..7_XXXX_TEMP", eCat)
    elif "HSC" in eType:
        if "OAM" in eType:
            find_SA(eType, eCat)
        elif "VOLTAGE" in eType:
            find_SA("XXXX_HSC_VOLTAGE", eCat)
        elif "CURRENT" in eType:
            find_SA("XXXX_HSC_CURRENT", eCat)
        elif "TEMP" in eType:
            find_SA("XXXX_HSC_TEMP", eCat)
        elif "STATUS" in eType:
            find_SA("XXXX_HSC_STATUS", eCat)
    elif "_TEMP" in eType:
        if "RETIMER" in eType:
            find_SA("RETIMER_XXXX_TEMP", eCat)
        elif ("DIE" or "MEMORY") in eType:
            find_SA(eType, eCat)
    elif "IBC" in eType:
        if "VOLTAGE" in eType:
            find_SA("IBC_VOLTAGE", eCat)
        elif "CURRENT" in eType:
            find_SA("IBC_CURRENT", eCat)
        elif "TEMP" in eType:
            find_SA("IBC_TEMP", eCat)
        elif "STATUS" in eType:
            find_SA("IBC_STATUS", eCat)
    if "ResourceErrorsDetected" in eCat:
        if "Read" in eType:
            find_SA("Read data failure", eCat)
        elif "Write" in eType:
            find_SA("Write data failure", eCat)
        elif "Open" in eType:
            find_SA("Open data failure", eCat)
        elif "SPI" in eType:
            if "IFWI" in eType:
                find_SA("IFWI", eCat)
            if "SMC" in eType:
                find_SA("SMC", eCat)
            if "UBB_FPGA" in eType:
                find_SA("UBB_FPGA", eCat)
        elif "ERoT" in eType:
            find_SA(eType, eCat)
        else:
            find_SA("UnCorr", eCat)
    if "ResourceErrorsDetectedOEM" in eCat:
        if "Fatal" in eType:
            find_SA("Fatal", eCat)
        elif "SMC" in eType:
            if "LD" in eType:
                find_SA("LD", eCat)
            if "Parity" in eType:
                find_SA("Parity", eCat)
            if "Timeout" in eType:
                find_SA("Timeout", eCat)
        elif "UBB" in eType:
            if "LD" in eType:
                find_SA("LD", eCat)
            if "Parity" in eType:
                find_SA("Parity", eCat)
            if "Timeout" in eType:
                find_SA("Timeout", eCat)
    if "ResourceErrorThresholdExceeded" in eCat:
        if "count" in eType:
            find_SA("count", eCat)
    if "ResourceIncompatibleLocationOEM" in eCat:
        find_SA("detected", eCat)
    if "ResourceNotFound" in eCat:
        find_SA("named", eCat)
    if "ResourcePerfChange" in eCat:
        if "16" in eType:
            find_SA("16", eCat)
        elif "2.5" in eType:
            find_SA("2.5", eCat)
        elif "5" in eType:
            find_SA("5", eCat)
        elif "8" in eType:
            find_SA("8", eCat)
        elif "x12" in eType:
            find_SA("x12", eCat)
        elif "x1" in eType:
            find_SA("x1", eCat)
        elif "x2" in eType:
            find_SA("x2", eCat)
        elif "x4" in eType:
            find_SA("x4", eCat)
        elif "x8" in eType:
            find_SA("x8", eCat)
        elif "Undefined" in eType:
            find_SA("Undefined", eCat)
    if "ResourceRetryFailOEM" in eCat:
        if "ErotActiveFlashConfigRead" in eType:
            find_SA("ErotActiveFlashConfigRead", eCat)
        elif "ErotBPRRead" in eType:
            find_SA("ErotBPRRead", eCat)
        elif "ErotGetComponentInfo" in eType:
            find_SA("ErotGetComponentInfo", eCat)
    if "ResourceSelfTestFailed" in eCat:
        if "eRoT API" in eType:
            find_SA("eRoT API", eCat)
        elif "Erot" in eType:
            find_SA("Erot", eCat)
        elif "Boot controller data abort failed" in eType:
            find_SA("Boot controller data abort failed", eCat)
        elif "Unhandled" in eType:
            find_SA("Unhandled", eCat)
        elif "Unknown" in eType:
            find_SA("Unknown", eCat)
        elif "Unsupported" in eType:
            find_SA("Unsupported", eCat)
        elif "Firmware loading failed" in eType:
            find_SA("Firmware loading failed", eCat)
        elif "HBM bist" in eType:
            find_SA("HBM bist", eCat)
        elif "HBM mem" in eType:
            find_SA("HBM mem", eCat)
        elif "Memory train" in eType:
            find_SA("Memory train", eCat)
        elif "USR CP" in eType:
            find_SA("USR CP", eCat)
        elif "USR DP" in eType:
            find_SA("USR DP", eCat)
        elif "WAFL" in eType:
            find_SA("WAFL", eCat)
        elif "XGMI" in eType:
            find_SA("XGMI", eCat)
        elif "IFWI" in eType:
            find_SA("IFWI", eCat)
        elif "Remote Management Controller" in eType:
            find_SA("Remote Management Controller", eCat)
        elif "Retimer" in eType:
            find_SA("Retimer", eCat)
        elif "UBB" in eType:
            find_SA("UBB", eCat)
        elif "VR" in eType:
            find_SA("VR", eCat)
        elif "Boot controller generic failed" in eType:
            find_SA("Boot controller generic failed", eCat)
    if "ResourceStatusChangedCritical" in eCat:
        if "Die" in eType:
            find_SA("Die", eCat)
        elif "HBM" in eType:
            find_SA("HBM", eCat)
        elif "PWRBRK" in eType:
            find_SA("PWRBRK", eCat)
    if "ResourceStatusChangedCriticalOEM" in eCat:
        if "power good" in eType:
            find_SA("power good", eCat)
        elif "UBB" in eType:
            if "_STATUS" in eType:
                find_SA("UBB_XXXX_STATUS", eCat)
        elif "HSC" in eType:
            if "OAM" in eType:
                find_SA(eType, eCat)
            else:
                find_SA("XXXX_HSC_STATUS", eCat)
        elif "IBC" in eType:
            find_SA(eType, eCat)
        elif "_STATE" in eType:
            find_SA("_STATE", eCat)
        elif "RETIMER" in eType:
            find_SA("RETIMER_XXXX_STATUS", eCat)
        elif "3V3" in eType:
            find_SA(eType, eCat)
        elif "OAM" in eType:
            find_SA("OAM_0..7_XXXX_STATUS", eCat)
    if "ResourceUnrecognizedOEM" in eCat:
        find_SA("resource", eCat)
    if "ResourceWarningThresholdExceeded" in eCat:
        find_SA("count", eCat)
    if "RevocationFailedOEM" in eCat:
        if "APCFG" in eType:
            find_SA("APCFG", eCat)
        elif "ERoT" in eType:
            find_SA("ERoT", eCat)
        elif "IFWI" in eType:
            find_SA("IFWI", eCat)
        elif "Retimer Secure" in eType:
            find_SA("Retimer Secure", eCat)
        elif "Retimer" in eType:
            find_SA("Retimer", eCat)
        elif "RM" in eType:
            find_SA("RM", eCat)
        elif "SMC_FPGA" in eType:
            find_SA("SMC_FPGA", eCat)
        elif "SMC" in eType:
            find_SA("SMC", eCat)
        elif "UBB" in eType:
            find_SA("UBB", eCat)
    if "SecureFWUnexpectedRespWarning" in eCat:
        find_SA("SMC", eCat)
    if "TemperatureAssertCriticalFaultOEM" in eCat:
        find_SA("Fault", eCat)
    if "TransferFailed" in eCat:
        find_SA("image", eCat)
    if "VerificationFailed" in eCat:
        if "IFWI" in eType:
            find_SA("IFWI", eCat)
        elif "Retimer" in eType:
            find_SA("Retimer", eCat)
        elif "RM_" in eType:
            find_SA("RM_", eCat)
        elif "RM" in eType:
            find_SA("RM", eCat)
        elif "UBB" in eType:
            find_SA("UBB", eCat)
        elif "VR" in eType:
            find_SA("VR", eCat)
    if "VerificationFailedOEM" in eCat:
        if "APCFG" in eType:
            front = "Verification of image 'APCFG' at 'ERoT' failed. Reason: '"
        elif "IFWI" in eType:
            front = "Verification of image 'IFWI' at 'ERoT' failed. Reason: '"
        elif "Retimer Secure" in eType:
            front = "Verification of image 'Retimer Secure' at 'ERoT' failed. Reason: '"
        elif "Retimer" in eType:
            front = "Verification of image 'Retimer' at 'ERoT' failed. Reason: '"
        elif "RM_" in eType:
            front = "Verification of image 'RM_0..7' at 'ERoT' failed. Reason: '"
        elif "RM" in eType:
            front = "Verification of image 'RM' at 'ERoT' failed. Reason: '"
        elif "SMC_FPGA" in eType:
            front = "Verification of image 'SMC_FPGA' at 'ERoT' failed. Reason: '"
        elif "SMC" in eType:
            front = "Verification of image 'SMC' at 'ERoT' failed. Reason: '"
        elif "UBB_FPGA" in eType:
            front = "Verification of image 'UBB_FPGA' at 'ERoT' failed. Reason: '"
        elif "VR" in eType:
            front = "Verification of image 'VR_0..7' at 'ERoT' failed. Reason: '"
        if "key Id" in eType:
            end = "Bad key Id'"
        elif "signature" in eType:
            end = "Bad signature'"
        elif "BKC mismatch" in eType:
            end = "BKC mismatch'"
        elif "Component already" in eType:
            end = "Component already verified'"
        elif "Component id" in eType:
            end = "Component id mismatch'"
        elif "Hash mismatch" in eType:
            end = "Hash mismatch'"
        elif "Internal Error" in eType:
            end = "Internal Error processing response'"
        elif "Invalid Component" in eType:
            end = "Invalid Component id'"
        elif "Invalid Request" in eType:
            end = "Invalid Request'"
        elif "Key invalid" in eType:
            end = "Key invalid'"
        elif "Transfer failed" in eType:
            end = "Transfer failed'"
        elif "Unknown OpCode" in eType:
            end = "Unknown OpCode'"
        elif "Verify Failed" in eType:
            end = "Verify Failed'"
        find_SA(front + end, eCat)


def open_redfish(filename, verbose=False):
    global line_flag
    line_flag = 0
    global errorFound
    errorFound = 0
    with open(filename, "r") as redfish_prior:
        # Read each line in the file
        for line in redfish_prior:
            # Print each line
            prior_str = line.strip()
            prior_str = prior_str.split(",")
            red_cat = prior_str[0].split(".")
            red_cat.reverse()
            sort_REDFISH(prior_str[1], red_cat[0])
            if verbose:
                print(prior_str)  # Print all of the log
            if line_flag == 1:
                if not verbose:
                    print(prior_str)  # Print only the failing line
                print(
                    "___________________________________________________________________________________________________"
                )
                line_flag = 0
    redfish_prior.close()

    return errorFound


def filter_and_highlight_logs(
    exclude_patterns, include_pattern, log_file, base_dir="."
):
    """
    Searches obmcdump_*/journal.log files and prints lines that match include_pattern, but exclude
    exclude_patter
    Highlights matching words in red.

    Args:
        base_dir (str): Directory to start searching from. Defaults to current directory.
        log_file: Log file to be parsed
        exclude_patterns: Array of regular expressions to exclude
        include_pattern: Regular expression to include
    """

    # ANSI escape codes for red text
    RED = "\033[31m"
    RESET = "\033[0m"

    for root, dirs, files in os.walk(base_dir):
        if os.path.basename(root).startswith("obmcdump_"):
            for file in files:
                if file == log_file:
                    path = os.path.join(root, file)
                    try:
                        with open(path, "r", encoding="utf-8", errors="ignore") as f:
                            for line in f:
                                if any(p.search(line) for p in exclude_patterns):
                                    continue
                                if include_pattern.search(line):
                                    highlighted = include_pattern.sub(
                                        lambda m: f"{RED}{m.group(0)}{RESET}",
                                        line.rstrip(),
                                    )
                                    print(highlighted)
                    except Exception as e:
                        print(f"Error reading {path}: {e}")


def count_unexpected_or_critical_logs(
    exclude_patterns, include_pattern, log_file, base_dir="."
):
    """
    Counts the number of lines matching 'unexpected' or 'critical' in journal.log files
    under directories starting with 'obmcdump_', excluding certain patterns.

    Args:
        base_dir (str): Directory to start searching from. Defaults to current directory.
        log_file: Log file to be parsed
        exclude_patterns: Array of regular expressions to exclude
        include_pattern: Regular expression to include

    Returns:
        int: The total count of matching lines.
    """

    match_count = 0

    # Look through all directories starting with 'obmcdump_'
    for root, dirs, files in os.walk(base_dir):
        if os.path.basename(root).startswith("obmcdump_"):
            for file in files:
                if file == log_file:
                    log(f"Parsing {log_file}")
                    file_path = os.path.join(root, file)
                    try:
                        with open(
                            file_path, "r", encoding="utf-8", errors="ignore"
                        ) as f:
                            for line in f:
                                # Skip if the line matches any exclude pattern
                                if any(p.search(line) for p in exclude_patterns):
                                    continue
                                # Count if the line matches the include pattern
                                if include_pattern.search(line):
                                    match_count += 1
                    except Exception as e:
                        print(f"Error reading {file_path}: {e}")

    return match_count


def logs_all_parse(file_name_all_logs, log_folder):
    """
    Parses AllLogs, displays information, and checks for critical failures.

    Args:
        file_name_all_logs (str): The path to the AllLogs .tar.xz file.
        log_folder (str): The path to the folder to store logs.
    """
    log("Parsing AllLogs")

    if not file_name_all_logs:
        error_script("AllLogs log file not specified, set fileNameAllLogs variable")

    if not os.path.exists(file_name_all_logs):
        error_script(f"Log {file_name_all_logs} not found")

    try:
        with tarfile.open(file_name_all_logs, "r:xz") as tar:
            members = tar.getnames()
            obmcdump_count = sum("obmcdump_" in name for name in members)
    except tarfile.ReadError:
        error_script(f"{file_name_all_logs} is not a valid tarball")
        return  # Exit, as error_script does not return.

    if obmcdump_count != 0:
        log(f"Decompressing {file_name_all_logs}")
    else:
        error_script(f"{file_name_all_logs} is not a valid tarball")

    try:
        all_logs_full_path = os.path.abspath(file_name_all_logs)

        # Create the log folder if it does not exist
        os.makedirs(log_folder, exist_ok=True)
        # Change the current directory to the log folder.  This is the equivalent of pushd
        os.chdir(log_folder)

        # Remove any existing obmcdump_* directories
        for entry in os.listdir("."):  # Use '.' to refer to the current directory
            if entry.startswith("obmcdump_"):
                shutil.rmtree(entry)

        # Extract the tarball
        with tarfile.open(all_logs_full_path, "r:xz") as tar:  # Use absolute path
            tar.extractall()

        # Decompress .gz files
        for root, dirs, files in os.walk("."):
            if os.path.basename(root).startswith("obmcdump_"):
                for file in files:
                    if file.endswith(".gz"):
                        gz_path = os.path.join(root, file)
                        decompressed_path = os.path.join(
                            root, file[:-3]
                        )  # Remove '.gz'

                        # print(f"Decompressing: {gz_path} -> {decompressed_path}")

                        try:
                            with gzip.open(gz_path, "rb") as f_in:
                                with open(decompressed_path, "wb") as f_out:
                                    shutil.copyfileobj(f_in, f_out)
                        except Exception as e:
                            print(f"Failed to decompress {gz_path}: {e}")

        # journal.log
        log_file = "journal.log"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Utilization Sensor", re.IGNORECASE),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(unexpected|critical)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        journal_errors = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if journal_errors != 0:
            log(f"{log_file} has {journal_errors} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        # power-sequence_journal.txt
        log_file = "power-sequence_journal.txt"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Module Power Good Register 0x61 value is ff"),
            re.compile(r"Module Power good Received"),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(Module Power Good|CRITICAL)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        power_good_errors = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if power_good_errors != 0:
            log(f"{log_file} has {power_good_errors} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        # journal.log.1
        log_file = "journal.log.1"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Utilization Sensor", re.IGNORECASE),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(unexpected|critical)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        journal_errors1 = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if journal_errors1 != 0:
            log(f"{log_file} has {journal_errors1} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        # journal.log.2
        log_file = "journal.log.2"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Utilization Sensor", re.IGNORECASE),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(unexpected|critical)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        journal_errors2 = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if journal_errors2 != 0:
            log(f"{log_file} has {journal_errors2} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        # redfish_log_w_index
        redfish_log_errors = 0
        log_file = "redfish_log_w_index"

        # Look through all directories starting with 'obmcdump_'
        for root, dirs, files in os.walk("."):
            if os.path.basename(root).startswith("obmcdump_"):
                for file in files:
                    if file == log_file:
                        log(f"Parsing {log_file}:")
                        path = os.path.join(root, file)
                        redfish_log_errors = open_redfish(path, verbose=VERBOSE)

        if redfish_log_errors != 0:
            log(f"{log_file} has {redfish_log_errors} errors")

        # redfish_log_w_index.1
        redfish_log_errors1 = 0
        log_file = "redfish_log_w_index.1"

        # Look through all directories starting with 'obmcdump_'
        for root, dirs, files in os.walk("."):
            if os.path.basename(root).startswith("obmcdump_"):
                for file in files:
                    if file == log_file:
                        log(f"Parsing {log_file}:")
                        path = os.path.join(root, file)
                        redfish_log_errors1 = open_redfish(path, verbose=VERBOSE)

        if redfish_log_errors1 != 0:
            log(f"{log_file} has {redfish_log_errors1} errors")

        # journal.log.lastboot
        log_file = "journal.log.lastboot"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Utilization Sensor", re.IGNORECASE),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(unexpected|critical)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        journal_lastboot_errors = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if journal_lastboot_errors != 0:
            log(f"{log_file} has {journal_lastboot_errors} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        # journal.log.lastboot.1
        log_file = "journal.log.lastboot.1"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Utilization Sensor", re.IGNORECASE),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(unexpected|critical)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        journal_lastboot_errors1 = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if journal_lastboot_errors1 != 0:
            log(f"{log_file} has {journal_lastboot_errors1} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        # journal.log.lastboot.2
        log_file = "journal.log.lastboot.2"
        # Patterns to exclude
        exclude_patterns = [
            re.compile(r"enter boot critical", re.IGNORECASE),
            re.compile(r"leave boot critical", re.IGNORECASE),
            re.compile(r"Utilization Sensor", re.IGNORECASE),
        ]
        # Pattern to include
        include_pattern = re.compile(r"(unexpected|critical)", re.IGNORECASE)

        # Look through all directories starting with 'obmcdump_'
        journal_lastboot_errors2 = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if journal_lastboot_errors2 != 0:
            log(f"{log_file} has {journal_lastboot_errors2} errors:")
            filter_and_highlight_logs(exclude_patterns, include_pattern, log_file)

        log("Parsing CPERs")

        for root, dirs, files in os.walk("."):
            if os.path.basename(root).startswith("obmcdump_"):
                for file in files:
                    if file.endswith(".cper") and not file.startswith("corrected"):
                        log(f"Parsing {file}")
                        path = os.path.join(root, file)
                        rc, jsonobj = cdump_analyzer.analyze_cper(path, verbose=VERBOSE)
                        if rc == 0:
                            print(json.dumps(jsonobj["triage_result"], indent=4))
                        else:
                            print(f"analyze_cper failure with rc: {rc}")

        # Report all count of CPERs by category
        log_file = "dreport.log"

        exclude_patterns = []  # Patterns to exclude
        include_pattern = re.compile(r"\.cper")  # Pattern to include
        cper_count = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        exclude_patterns = []  # Patterns to exclude
        include_pattern = re.compile(r"(/Boot*.\.cper)", re.IGNORECASE)
        cper_boot_count = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        exclude_patterns = [
            re.compile(r"non", re.IGNORECASE),
        ]  # Patterns to exclude
        include_pattern = re.compile(r"(/Fatal.*\.cper)", re.IGNORECASE)
        cper_fatal_count = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        exclude_patterns = []  # Patterns to exclude
        include_pattern = re.compile(r"(/corrected.*\.cper)", re.IGNORECASE)
        cper_corrected_count = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        exclude_patterns = [
            re.compile(r"uncorrectednonfatal", re.IGNORECASE),
        ]  # Patterns to exclude
        include_pattern = re.compile(r"(/uncorrected.*\.cper&)", re.IGNORECASE)
        cper_uncorrected_count = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        exclude_patterns = []  # Patterns to exclude
        include_pattern = re.compile(r"(/uncorrectednonfatal.*\.cper)", re.IGNORECASE)
        cper_uncorrected_nonfatal_count = count_unexpected_or_critical_logs(
            exclude_patterns, include_pattern, log_file
        )

        if cper_count != 0:
            log(f"Total CPERs found: {cper_count}")

        if cper_boot_count != 0:
            print(f"Boot CPERs found: {cper_boot_count}")

        if cper_fatal_count != 0:
            print(f"Fatal CPERs found: {cper_fatal_count}")

        if cper_uncorrected_count != 0:
            print(f"Uncorrected CPERs found: {cper_uncorrected_count}")

        if cper_corrected_count != 0:
            print(
                f"Corrected CPERs found: {cper_corrected_count}, these can safely be ignored"
            )

        if cper_uncorrected_nonfatal_count != 0:
            print(
                f"Uncorrected Non-fatal CPERs found: {cper_uncorrected_nonfatal_count}, these can safely be ignored"
            )

    except Exception as e:
        error_script(f"An unexpected error occurred: {e}")
    finally:
        # Change back to the original directory
        os.chdir("..")

    # Reprint the error count of the highest priority file

    if journal_errors != 0:
        error_device(
            f"{journal_errors} unexpected or critical error in journal.log.  Please review all errors starting with the first at the top of this log."
        )

    if power_good_errors != 0:
        error_device(
            f"{power_good_errors} power good error in power-sequence_journal.txt.  Please review all errors starting with the first at the top of this log."
        )

    if journal_errors1 != 0:
        error_device(
            f"{journal_errors1} unexpected or critical error in journal.log.1.  Please review all errors starting with the first at the top of this log."
        )

    if journal_errors2 != 0:
        error_device(
            f"{journal_errors2} unexpected or critical error in journal.log.2.  Please review all errors starting with the first at the top of this log."
        )

    if redfish_log_errors != 0:
        error_device(
            f"{redfish_log_errors} errors in redfish_log_w_index.  Please review all errors starting with the first at the top of this log."
        )

    if redfish_log_errors1 != 0:
        error_device(
            f"{redfish_log_errors1} errors in redfish_log_w_index.1.  Please review all errors starting with the first at the top of this log."
        )

    if journal_lastboot_errors != 0:
        error_device(
            f"{journal_lastboot_errors} unexpected or critical error in journal.log.lastboot.  Please review all errors starting with the first at the top of this log."
        )

    if journal_lastboot_errors1 != 0:
        error_device(
            f"{journal_lastboot_errors1} unexpected or critical error in journal.log.lastboot1.  Please review all errors starting with the first at the top of this log."
        )

    if journal_lastboot_errors2 != 0:
        error_device(
            f"{journal_lastboot_errors2} unexpected or critical error in journal.log.lastboot2.  Please review all errors starting with the first at the top of this log."
        )

    if cper_boot_count != 0:
        error_device(
            f"{cper_boot_count} boot CPERs.  Please review all errors starting with the first at the top of this log."
        )

    if cper_fatal_count != 0:
        error_device(
            f"{cper_fatal_count} fatal CPERs.  Please review all errors starting with the first at the top of this log."
        )

    if cper_uncorrected_count != 0:
        error_device(
            f"{cper_uncorrected_count} uncorrected CPERs.  Please review all errors starting with the first at the top of this log."
        )

    if cper_corrected_count > 9999:
        error_device(f"Excessive corrected CPERs count of {cper_corrected_count}")

    if cper_uncorrected_nonfatal_count > 99:
        error_device(
            f"Excessive uncorrected non-fatal CPERs count of {cper_uncorrected_nonfatal_count}"
        )

    log("No errors found in any log")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        error_script(
            "Please provide the log folder and the name of the AllLogs .tar.xz file as command-line arguments."
        )

    # Create the log folder.
    os.makedirs(log_folder, exist_ok=True)

    # Redirect standard output and standard error to a log file.
    timestamp = datetime.datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    log_file_name = os.path.join(
        log_folder,
        f"{timestamp}_{os.path.basename(file_name_all_logs)}_parsingAllLogs.log",
    )

    # Tee all output to log_file_name and the terminal
    Tee(log_file_name)

    log(f"Logs will be stored under {log_folder}")

    # Call the main function.
    logs_all_parse(file_name_all_logs, log_folder)

    log(f"Please review {log_file_name} in the {log_folder} folder")
