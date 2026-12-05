# Personal Cam on your PC and iPhone

## Windows

Extract the entire Windows x64 ZIP to a folder you can keep. Open **PersonalCam.exe** from that folder. Keep the capture helper and the `_internal` folder beside it. The local candidate is unsigned and Windows may display a reputation prompt. Compare the ZIP's SHA-256 against its accompanying checksum before opening it.

Connect both devices to your trusted home network. Windows needs to classify this network as **Private**. If two eligible adapters are active, pick one in **Settings**. In **Phone setup**, choose **Configure firewall** and approve the Windows prompt. The rule is limited to this app, the selected interface and IPv4 subnet, TCP 45180 and UDP 45181–45184. A guest network that isolates devices will not work.

For a stable shortcut, reserve the PC's current local IPv4 address in your router's DHCP settings. If its address changes, run **Configure firewall** again, remove the old paired phone in Windows, and add the new address to the iPhone Home Screen. The existing Personal Cam CA can trust the newly issued leaf certificate. Personal Cam needs neither router port forwarding nor internet access while running.

## One-time iPhone setup

1. In Windows **Phone setup**, choose **Export CA certificate**. Copy that exact public `.cer` to the iPhone using a USB storage device you control and open it from Files. You can also use an existing authenticated file-transfer channel you control. Trust this CA only if you received it directly from your own PC. The Windows screen shows its SHA-256 fingerprint. If your iOS build does not accept the certificate from Files, stop and report the observed behavior.
2. Open **Settings** and install the downloaded profile. Then enable full trust for the matching Personal Cam CA under **General → About → Certificate Trust Settings**. Keep the private key on the PC. A trusted CA can authenticate certificates, so remove its iPhone trust if you retire or reset Personal Cam.
3. Type the HTTPS address shown in Windows into Safari. If Safari warns about the certificate, check the address and installation before continuing. In Safari, choose **Share → Add to Home Screen**. Open the new icon.
4. On Windows, choose **Start pairing**. Enter its eight-digit code on the iPhone and choose **Approve phone** on Windows only when you initiated that request.

## Everyday use

1. Open Personal Cam on Windows and press **Start**.
2. Open the Home Screen icon on the iPhone. Tap **Tap to watch and listen** if Safari requests a playback gesture.
3. Press **Stop** on Windows when finished. Closing the Windows app stops capture as well.

Only capture where you have permission. Choose **Settings** while stopped to change the camera or microphone. Use **Remove paired phone** in **Phone setup** to revoke access and end its session. A new shortcut or erased iPhone website data may require pairing again. Resume after sleep by pressing **Start** on Windows.

## Remove or reset

Close the app and run `Remove-PersonalCam.ps1` from the extracted folder to remove local data and the firewall rules. Approve the narrowly scoped admin step, then delete the portable folder if uninstalling. On the iPhone, remove the Personal Cam profile in **Settings → General → VPN & Device Management** and remove the Home Screen icon. If resetting trust, open the Windows app again to generate a new CA and repeat enrollment.
