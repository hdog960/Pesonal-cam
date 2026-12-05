# Threat model

Personal Cam assumes an owner-operated Windows PC and an uncompromised iPhone. A neighboring unpaired LAN client can reach the public setup page on the selected interface but cannot obtain an SDP answer or live media. Pairing requires a code and desktop approval. The persistent browser cookie is scoped to the HTTPS origin and the PC stores a DPAPI-protected verifier.

The HTTPS listener binds only to a selected Private profile physical IPv4 interface. The Windows rules scope UDP and TCP to that interface and its actual subnet. The media listener sends ICE only to the authenticated request's LAN address and uses DTLS-SRTP. The app requires an independently transferred public CA before pairing. The CA and host keys are stored under the Windows account using DPAPI. The local CA signing key is retained in that protected vault to issue replacement leaves.

The app has no media-file writer, external ICE servers, telemetry, or remote control API. It keeps bounded frames in process memory and uses anonymous IPC for capture. OS paging, diagnostics, endpoint malware, a stolen cookie, a compromised CA key, and someone using an unlocked paired phone are outside these protections. There is no forensic guarantee.
