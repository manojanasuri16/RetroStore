# Run the RetroStore relay on an Oracle Cloud free VM

The phone needs plain HTTP, so the relay listens on port 80 of a VM with a public IP.

## 1. Create the VM (Oracle Cloud console)
1. Sign up at cloud.oracle.com (Always Free tier; a card is asked for verification only).
2. Compute > Instances > Create instance. Image: **Ubuntu 22.04 or 24.04**. Shape: an Always Free one (VM.Standard.E2.1.Micro or Ampere A1). Keep "Assign a public IPv4 address" on. Add your SSH public key (`~/.ssh/id_ed25519.pub`).
3. Open port 80: Instance > Subnet > Security list > Add ingress rule: source `0.0.0.0/0`, TCP, destination port `80`.
4. Optional but recommended: Networking > Reserved public IP, so the address never changes (the phone stores it).

## 2. Install the relay
From this PC (replace IP):

    scp ../../relay.py retrostore-relay.service install.sh ubuntu@IP:~/
    ssh ubuntu@IP 'sudo sh install.sh'

It prints `local check: HTTP 200` when it works. Check from outside: `curl http://IP/catalog.txt | head -3`.

## 3. Phone
RetroStore > Options > Server address: `IP` (port 80 needs no `:port`).

## Updating
Copy the new `relay.py` again and `ssh ubuntu@IP 'sudo cp relay.py /opt/retrostore-relay/ && sudo systemctl restart retrostore-relay'`.
Logs: `ssh ubuntu@IP 'journalctl -u retrostore-relay -n 50'`.

The relay only proxies downloads under the allow-list in `relay.py` (github.com/manojanasuri16/...), so the VM is not an open proxy.
