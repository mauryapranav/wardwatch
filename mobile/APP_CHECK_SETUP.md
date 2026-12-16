# Firebase App Check Setup

## Flutter Configuration
App Check is initialized in `lib/main.dart`:
- **Android (Production)**: PlayIntegrity provider
- **Android (Emulator/Debug)**: DebugProvider (`kDebugMode` conditional)
- **iOS (Production)**: DeviceCheck provider
- **iOS (Simulator/Debug)**: DebugProvider (`kDebugMode` conditional)

## Firebase Console
After deployment, enable App Check enforcement in:
1. Firebase Console > App Check > Apps
2. Enable enforcement for Firestore, Storage, and Cloud Functions
3. Register your Android SHA-1 fingerprint and iOS bundle ID

## Cloud Functions
All callable Cloud Functions call `verifyAppCheckCallable(context)` from
`functions/verify_app_check.js` before processing.

## Debug Token
For development, set the debug token in Firebase Console under App Check > Apps > Your app > Debug tokens.
NEVER commit debug tokens to source control.
