# Guardian X — Security and IP handling

**This repository must remain private.** It contains an experimental IoT safety monitoring and emergency-coordination project, not a certified life-safety system.

## Before uploading any files

1. Remove real Wi-Fi credentials, device tokens, GSM/SIM credentials, API keys, signing keys, user records and sensitive incident imagery.
2. Review embedded constants in all `firmware/**/*.ino` files, Android build configs and web/backend files. `.gitignore` does not protect secrets *already embedded inside source code*.
3. Use local environment variables or installer-managed secrets. Replace credentials with nonfunctional `REPLACE_ME` values in committed templates.
4. Keep production databases, captured incident photos, personal data, APK build outputs and backups outside the repository.
5. Share access with collaborators only if needed, and use least privilege. Never make the repository public without separate security and IP review.
6. If a credential was committed, immediately revoke or rotate it; deleting the file from the latest commit does not remove historical exposure.

## Safety limitation

Software alerts, sensor values and rule-based risk indicators are not a substitute for approved local alarms or professionally commissioned fire-safety systems. Hardware commissioning, calibration, access control and alert-delivery behavior must be verified before any deployment.

## YIIC Week 1

The assignment requests the GitHub and Replit *usernames*. It does not require the full project source to be public or submitted in a repository.
