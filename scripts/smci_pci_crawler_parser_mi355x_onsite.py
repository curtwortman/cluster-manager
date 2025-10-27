import json
import pprint
import subprocess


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
device_names = ["bepnic1", "bepnic2", "bepnic3", "bepnic4", "bepnic5", "bepnic6", "bepnic7", "bepnic8"]
slot_to_device_name_mapping = dict(zip(slots, device_names))

for nic in cards_list['nic']:
    bdf = nic['pcie_bdf']
    for k, v in output.items():
        try:
            if v['addr'] == bdf:
                slot = v['location'].split(",")[0]
                name = f"{slot_to_device_name_mapping[slot]}p1"
                with open('83-amd-mrc-inteface-name.rules', 'a') as udev_file:
                    udev_file.write(f"# udev rule for pcie bdf {bdf} \n")
                lif_info = get_nicctl_lif(bdf)
                lif = json.loads(lif_info)
                for sub_lif in lif['nic'][0]['lif']:
                    if sub_lif['status']['hw_id'] == '67':
                        with open('83-amd-mrc-inteface-name.rules', 'a') as udev_file:
                            udev_file.write(f"SUBSYSTEM==\"net\", ACTION==\"add\", DRIVERS==\"?*\", ATTR{{address}}==\"{sub_lif['spec']['mac_address']}\", KERNEL==\"*\", NAME=\"{name}\"")
                            udev_file.write("\n")
        except:
            pass
