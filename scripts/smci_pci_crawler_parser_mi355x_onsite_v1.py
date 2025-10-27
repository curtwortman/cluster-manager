import json
import yaml
import pprint
import subprocess
from pathlib import Path

NODE=9

p = subprocess.Popen("sudo pcicrawler -j", shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
out, err = p.communicate()
output = json.loads(out)
#print(out)

p = subprocess.Popen("sudo nicctl show card -j", shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
out, err = p.communicate()
cards_list = json.loads(out)

def get_nicctl_lif(bus_id):
    p = subprocess.Popen(f"sudo nicctl show lif -b {bus_id} -j", shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    out, err = p.communicate()
    return out

with open('83-amd-mrc-inteface-name.rules', 'w') as udev_file:
    udev_file.write('')

slots = ["slot 21", "slot 22", "slot 23", "slot 24", "slot 25", "slot 26", "slot 27", "slot 28"]
device_names = ["benic1p1", "benic2p1", "benic3p1", "benic4p1", "benic5p1", "benic6p1", "benic7p1", "benic8p1"]
slot_to_device_name_mapping = dict(zip(slots, device_names))

with open('60-rdma-persistent-names.rules', 'w') as rdma_udev_file:
    rdma_udev_file.write('')

with open('83-amd-inteface-name.rules', 'a') as udev_file:
    udev_file.write('')
name_to_mac_dict = {}

for nic in cards_list['nic']:
    bdf = nic['pcie_bdf']
    for k, v in output.items():
        try:
            if v['addr'] == bdf:
                slot = v['location'].split(",")[0]
                name = f"{slot_to_device_name_mapping[slot]}"
                with open('83-amd-inteface-name.rules', 'a') as udev_file:
                    udev_file.write(f"# udev rule for pcie bdf {bdf} \n")
                with open('60-rdma-persistent-names.rules', 'a') as udev_file:
                    udev_file.write(f"# rdma persistent name rule for pcie bdf {bdf} \n")
                lif_info = get_nicctl_lif(bdf)
                lif = json.loads(lif_info)
                for sub_lif in lif['nic'][0]['lif']:
                    if sub_lif['status']['hw_id'] == '67':
                        with open('83-amd-inteface-name.rules', 'a') as udev_file:
                            udev_file.write(f"SUBSYSTEM==\"net\", ACTION==\"add\", DRIVERS==\"?*\", ATTR{{address}}==\"{sub_lif['spec']['mac_address']}\", KERNEL==\"*\", NAME=\"{name}\"")
                            udev_file.write("\n")
                        name_to_mac_dict[name] = sub_lif['spec']['mac_address']
                        with open('60-rdma-persistent-names.rules', 'a') as rdma_udev_file:
                            #ACTION=="add", KERNELS=="0000:04:00.0", SUBSYSTEM=="infiniband", PROGRAM="rdma_rename %k NAME_FIXED ionic_0"
                            rdma_udev_file.write(f'ACTION=="add", KERNELS=="{bdf}", SUBSYSTEM=="infiniband", PROGRAM="rdma_rename %k NAME_FIXED ionic_{device_names.index(name)}"\n')
        except:
            pass

print(name_to_mac_dict)
p = Path(f'node{NODE}_netplan.yaml')
with open(f'node{NODE}_netplan.yaml', 'r') as netplan_file:
    netplan_data = yaml.safe_load(netplan_file)
    for intf in netplan_data['network']['ethernets']:
        if intf in name_to_mac_dict:
            netplan_data['network']['ethernets'][intf]['match']['macaddress'] = name_to_mac_dict[intf]

p.write_text(yaml.safe_dump(netplan_data, sort_keys=False))


