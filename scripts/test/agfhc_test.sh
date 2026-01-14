#!/bin/bash
sudo /opt/amd/agfhc/agfhc -r all_lvl1 
sudo /opt/amd/agfhc/agfhc -r xgmi_lvl4 all_lvl5 hbm_lvl5 pcie_lvl4
sudo /opt/amd/agfhc/agfhc -t minihpl:d=3h
sudo /opt/amd/agfhc/agfhc -r hbm_lvl4 hbm_lvl1 
sudo /opt/amd/agfhc/agfhc -t minihpl:d=3h
