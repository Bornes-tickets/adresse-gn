# Sources natives Android « Viago DEV » (copie suivie par git)
Le dossier `mobile/viago-android/android/` est ignore par git. Ces copies evitent de perdre les modifications natives.
Pour reappliquer : copier les `.java` dans `android/app/src/main/java/gn/adresse/viago/dev/` et `AndroidManifest.xml` dans `android/app/src/main/`, puis recompiler dans Android Studio.
- ViagoNavService : service de premier plan (GPS + voix actifs ecran eteint / autre appli ouverte)
- MainActivity : demarre/arrete le service, fenetre flottante (image dans l'image) en quittant l'appli pendant un guidage
- ViagoVoicePlugin : la musique baisse pendant l'annonce vocale (focus audio) ; la voix suit la langue du telephone (parametre lang, methode languageAvailable). Un ancien APK reste en francais.
