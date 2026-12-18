# Fabriquer l'APK Viago pour les testeurs

L'application Android est une coque (Capacitor) qui charge le site Viago depuis le serveur.
Conséquence : **les changements du site (écran, guidage, voix web) arrivent chez les testeurs sans nouvel APK.**
Un nouvel APK n'est nécessaire que pour les changements **natifs** (`native-src/` : voix Android, service de guidage…).

## 1. Appliquer les sources natives
Voir `native-src/LISEZ-MOI.md` : copier les `.java` dans `android/app/src/main/java/gn/adresse/viago/dev/` et `AndroidManifest.xml` dans `android/app/src/main/`.
Puis dans ce dossier : `npx cap sync android`.

## 2. Créer la clé de signature (une seule fois)
Dans Android Studio : *Build > Generate Signed App Bundle / APK > APK > Create new…*
- Enregistrez le fichier `.jks` **hors du dépôt** (par exemple `C:\Users\Dieila\cles\viago-release.jks`).
- **Sauvegardez-le (et son mot de passe) ailleurs.** Si vous le perdez, les testeurs devront désinstaller l'application pour en installer une nouvelle.
- Ne l'envoyez jamais par message ni dans Git (le `.gitignore` bloque `*.jks`, `*.keystore`, `*.apk`).

## 3. Numéro de version
Dans `android/app/build.gradle` (bloc `defaultConfig`) : augmentez `versionCode` (1, 2, 3…) à **chaque** nouvel APK, et mettez `versionName` (ex. `"0.2.0"`).
Sans `versionCode` plus élevé, Android refuse de mettre à jour une version déjà installée.

## 4. Générer l'APK signé
*Build > Generate Signed App Bundle / APK > **APK** > release* (cochez la signature V2). Le fichier est dans `android/app/release/app-release.apk`.
Choisissez bien **APK** (pas *Android App Bundle*) : un `.aab` ne s'installe pas directement.

## 5. Publier
```
.\infra\deploy\publish-apk.ps1 -Apk C:\chemin\vers\app-release.apk -Version 0.2.0
```
Le fichier est vérifié (empreinte SHA-256 des deux côtés) puis mis en ligne. Page à partager : `/telecharger`.
Le déploiement du site (`deploy-web.ps1 -All`) doit avoir été fait une fois pour que la page existe.

## À savoir avant d'élargir les tests
- **Adresse du serveur** : l'APK charge `viago-vps.tail2e1adc.ts.net`. Pour des personnes hors de votre réseau, le *Funnel* Tailscale doit rester ouvert. Avant une vraie diffusion, prévoir un nom de domaine à soi (il faudra alors un nouvel APK qui pointe dessus).
- **Identité de l'application** : `gn.adresse.viago.dev` / « Viago DEV ». Changer cet identifiant plus tard oblige les testeurs à réinstaller (et efface leur acceptation de l'écran d'accueil). À décider **avant** un grand nombre de testeurs.
- **Google Play** : plus tard, avec un identifiant et un nom définitifs, une politique de confidentialité en ligne et la déclaration « sécurité des données » (position, vitesse agrégée anonyme).
