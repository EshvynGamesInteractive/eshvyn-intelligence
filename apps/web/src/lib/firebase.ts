/** Firebase Authentication. On only when the VITE_FIREBASE_* build variables are set (the live site); local dev keeps email+password. */
import { initializeApp, type FirebaseApp } from "firebase/app";
import { getAuth, type Auth } from "firebase/auth";

const env = import.meta.env;
const config = {
  apiKey: env.VITE_FIREBASE_API_KEY as string | undefined,
  authDomain: env.VITE_FIREBASE_AUTH_DOMAIN as string | undefined,
  projectId: env.VITE_FIREBASE_PROJECT_ID as string | undefined,
  appId: env.VITE_FIREBASE_APP_ID as string | undefined,
};

export const firebaseEnabled = !!(config.apiKey && config.authDomain && config.projectId && config.appId);

let app: FirebaseApp | null = null;
let auth: Auth | null = null;
export function firebaseAuth(): Auth | null {
  if (!firebaseEnabled) return null;
  if (!auth) { app = initializeApp(config); auth = getAuth(app); }
  return auth;
}

/** Current user's ID token (Firebase refreshes it automatically), or null when signed out / Firebase off. */
export async function idToken(): Promise<string | null> {
  const a = firebaseAuth();
  if (!a) return null;
  await a.authStateReady();
  return a.currentUser ? a.currentUser.getIdToken() : null;
}
