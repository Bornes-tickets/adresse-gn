"use client";

import {
  BadgeCheck,
  Building2,
  Flag,
  Heart,
  LocateFixed,
  Navigation,
  Share2,
  ShieldCheck,
} from "lucide-react";

import {
  useEffect,
  useState,
} from "react";

import NextLink from "next/link";

import { toast } from "sonner";

import { BeaconMap } from "@/components/BeaconMap";
import { ClaimDialog } from "@/components/ClaimDialog";
import { EstablishmentSheet } from "./establishment-sheet";
import { computeOpenState } from "@/features/viago/opening-hours";
import { fetchFiche } from "@/features/fiche/fiche-api";
import { Stars } from "@/features/fiche/fiche-sections";
import { InstallBanner } from "@/components/InstallBanner";
import { ReportSheet } from "@/components/ReportSheet";
import { ShareSheet } from "@/components/ShareSheet";
import { Button } from "@/components/ui/button";

import {
  getAddressDetail,
  logRouteLaunch,
} from "@/features/addresses/api";

import type {
  BeaconResult,
} from "@/features/addresses/types";

import {
  getClaimContext,
  type ClaimStatus,
} from "@/features/claims/api";

import {
  getFavoriteState,
  toggleFavorite,
} from "@/features/favorites/api";

import {
  useAuth,
} from "@/hooks/useAuth";

import {
  formatDistance,
  haversineKm,
} from "@/lib/geo";


type Props = {
  number: string;
};


function displayName(
  result: BeaconResult,
) {
  return (
    result.business_name ??
    result.name ??
    result.public_number
  );
}


function categoryLabel(
  category: string,
) {
  const labels:
    Record<string, string> = {
      restaurant:
        "Restaurant",

      hotel:
        "Hôtel",

      commerce:
        "Commerce",

      business:
        "Entreprise",

      residence:
        "Résidence",

      home:
        "Domicile",
    };

  return (
    labels[category] ??
    category
  );
}


export function AddressDetailPage({
  number,
}: Props) {
  const {
    isAuthenticated,
  } =
    useAuth();

  const [
    result,
    setResult,
  ] =
    useState<BeaconResult | null>(
      null,
    );

  const [
    beaconId,
    setBeaconId,
  ] =
    useState<string | null>(
      null,
    );

  const [
    loading,
    setLoading,
  ] =
    useState(true);

  const [
    error,
    setError,
  ] =
    useState<string | null>(
      null,
    );

  const [
    position,
    setPosition,
  ] =
    useState<{
      lat: number;
      lng: number;
    } | null>(null);

  const [
    geoError,
    setGeoError,
  ] =
    useState<string | null>(
      null,
    );

  const [
    shareOpen,
    setShareOpen,
  ] =
    useState(false);

  const [
    reportOpen,
    setReportOpen,
  ] =
    useState(false);

  const [
    claimOpen,
    setClaimOpen,
  ] =
    useState(false);

  const [
    establishmentOpen,
    setEstablishmentOpen,
  ] =
    useState(false);

  const [
    claimStatus,
    setClaimStatus,
  ] =
    useState<ClaimStatus>(
      null,
    );

  const [
    claimIsMine,
    setClaimIsMine,
  ] =
    useState(false);

  const [
    favoriteId,
    setFavoriteId,
  ] =
    useState<string | null>(
      null,
    );

  const [
    favoriteLoading,
    setFavoriteLoading,
  ] =
    useState(false);

  const [
    favoriteMutating,
    setFavoriteMutating,
  ] =
    useState(false);

  const [ficheRating, setFicheRating] = useState<{ average: number; count: number } | null>(null);

  useEffect(() => {
    if (!result?.business_name) {
      return;
    }
    const controller = new AbortController();
    fetchFiche(result.public_number, { signal: controller.signal })
      .then((fiche) => {
        if (fiche && fiche.rating.count > 0 && fiche.rating.average !== null) {
          setFicheRating({ average: fiche.rating.average, count: fiche.rating.count });
        }
      })
      .catch(() => { /* note indisponible : la carte reste complète sans elle */ });
    return () => controller.abort();
  }, [result?.business_name, result?.public_number]);


  useEffect(() => {
    const controller =
      new AbortController();

    async function load() {
      setLoading(true);
      setError(null);

      try {
        const response =
          await getAddressDetail(
            number,
            controller.signal,
          );

        if (
          response.status !==
            "found" ||
          !response.result
        ) {
          setResult(null);
          setBeaconId(null);

          setError(
            response.message ??
              "Adresse introuvable.",
          );

          return;
        }

        setResult(
          response.result,
        );

        setBeaconId(
          response.beacon_id,
        );
      } catch (err) {
        if (
          err instanceof
            DOMException &&
          err.name ===
            "AbortError"
        ) {
          return;
        }

        setResult(null);
        setBeaconId(null);

        setError(
          err instanceof Error
            ? err.message
            : "Impossible de charger cette adresse.",
        );
      } finally {
        if (
          !controller.signal.aborted
        ) {
          setLoading(false);
        }
      }
    }

    void load();

    return () => {
      controller.abort();
    };
  }, [number]);


  useEffect(() => {
    const controller =
      new AbortController();

    async function loadFavorite() {
      if (!isAuthenticated) {
        setFavoriteId(null);
        setFavoriteLoading(false);

        return;
      }

      setFavoriteLoading(true);

      try {
        const favorite =
          await getFavoriteState(
            number,
            controller.signal,
          );

        if (
          !controller.signal.aborted
        ) {
          setFavoriteId(
            favorite.favorite_id ??
              null,
          );
        }
      } catch (err) {
        if (
          err instanceof
            DOMException &&
          err.name ===
            "AbortError"
        ) {
          return;
        }

        if (
          !controller.signal.aborted
        ) {
          setFavoriteId(null);
        }
      } finally {
        if (
          !controller.signal.aborted
        ) {
          setFavoriteLoading(false);
        }
      }
    }

    void loadFavorite();

    return () => {
      controller.abort();
    };
  }, [
    isAuthenticated,
    number,
  ]);


  useEffect(() => {
    const controller =
      new AbortController();

    async function loadClaim() {
      if (!isAuthenticated) {
        setClaimStatus(null);
        setClaimIsMine(false);

        return;
      }

      try {
        const context =
          await getClaimContext(
            number,
            controller.signal,
          );

        if (
          !controller.signal.aborted
        ) {
          setClaimStatus(
            context.claim_status ??
              null,
          );

          setClaimIsMine(
            context.is_mine,
          );
        }

      } catch (err) {
        if (
          err instanceof DOMException &&
          err.name === "AbortError"
        ) {
          return;
        }

        if (
          !controller.signal.aborted
        ) {
          setClaimStatus(null);
          setClaimIsMine(false);
        }
      }
    }

    void loadClaim();

    return () => {
      controller.abort();
    };
  }, [
    isAuthenticated,
    number,
  ]);


  async function handleFavorite() {
    if (!isAuthenticated) {
      toast.info(
        "Connectez-vous pour enregistrer un favori.",
      );

      return;
    }

    if (favoriteMutating) {
      return;
    }

    setFavoriteMutating(true);

    try {
      const favorite =
        await toggleFavorite(
          number,
        );

      setFavoriteId(
        favorite.favorite_id ??
          null,
      );

      if (favorite.favorited) {
        toast.success(
          "Ajouté à vos favoris.",
        );
      } else {
        toast.success(
          "Retiré des favoris.",
        );
      }
    } catch (err) {
      toast.error(
        err instanceof Error
          ? err.message
          : (
              "Impossible de modifier " +
              "ce favori."
            ),
      );
    } finally {
      setFavoriteMutating(false);
    }
  }


  function demanderPosition() {
    if (
      !(
        "geolocation" in
        navigator
      )
    ) {
      setGeoError(
        "La géolocalisation n'est pas disponible sur cet appareil.",
      );

      return;
    }

    navigator.geolocation
      .getCurrentPosition(
        (pos) => {
          setGeoError(null);

          setPosition({
            lat:
              pos.coords
                .latitude,

            lng:
              pos.coords
                .longitude,
          });
        },

        () => {
          setGeoError(
            "L'accès à votre position a été refusé.",
          );
        },

        {
          enableHighAccuracy:
            true,

          timeout:
            10000,
        },
      );
  }


  useEffect(() => {
    if (
      typeof navigator ===
        "undefined" ||
      !navigator.permissions
        ?.query
    ) {
      return;
    }

    navigator.permissions
      .query({
        name:
          "geolocation" as PermissionName,
      })
      .then(
        (permission) => {
          if (
            permission.state ===
            "granted"
          ) {
            demanderPosition();
          }
        },
      )
      .catch(() => {
        // L'utilisateur pourra
        // déclencher manuellement
        // la géolocalisation.
      });
  }, []);


  if (loading) {
    return (
      <div className="relative h-[60vh] min-h-[760px] w-full bg-slate-100 md:h-[70vh] md:min-h-[760px]">
        <div className="h-full w-full animate-pulse bg-slate-100" />
      </div>
    );
  }


  /*
   * Snapshot local du résultat.
   *
   * À partir d'ici, on n'utilise plus directement
   * la variable d'état `result`. Cela évite que
   * TypeScript la considère de nouveau comme
   * potentiellement nulle dans les callbacks
   * et fonctions asynchrones du composant.
   */
  const currentResult =
    result;


  if (
    error ||
    currentResult === null
  ) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center bg-muted px-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
          <p className="font-mono text-lg text-primary">
            {number}
          </p>

          <p className="mt-3 text-sm text-muted-foreground">
            {error ??
              "Adresse introuvable."}
          </p>

          <Button
            asChild
            variant="outline"
            className="mt-5"
          >
            <NextLink href="/">
              Nouvelle recherche
            </NextLink>
          </Button>
        </div>
      </div>
    );
  }


  /*
   * Valeur définitivement non nulle.
   *
   * On la capture dans une constante explicitement typée
   * pour que TypeScript conserve ce type dans les fonctions
   * imbriquées et callbacks asynchrones.
   */
  const address: BeaconResult =
    currentResult;


  const currentLat =
    address.lat;

  const currentLng =
    address.lng;


  if (
    currentLat === null ||
    currentLng === null
  ) {
    return (
      <div className="flex min-h-[60vh] items-center justify-center bg-muted px-4">
        <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 text-center shadow-sm">
          <p className="font-mono text-lg text-primary">
            {number}
          </p>

          <p className="mt-3 text-sm text-muted-foreground">
            Cette adresse ne possède pas de position exploitable.
          </p>

          <Button
            asChild
            variant="outline"
            className="mt-5"
          >
            <NextLink href="/">
              Nouvelle recherche
            </NextLink>
          </Button>
        </div>
      </div>
    );
  }

  const distance =
    position
      ? formatDistance(
          haversineKm(
            position,
            {
              lat:
                currentLat,

              lng:
                currentLng,
            },
          ),
        )
      : null;


  const mapsUrl =
    `https://www.google.com/maps/dir/?api=1&destination=${currentLat},${currentLng}`;

  const wazeUrl =
    `https://www.waze.com/ul?ll=${currentLat},${currentLng}&navigate=yes`;



  return (
    <div className="relative h-[60vh] min-h-[760px] w-full md:h-[70vh] md:min-h-[760px]">
      <BeaconMap
        lat={currentLat}
        lng={currentLng}
        zoom={17}
        label={
          displayName(
            address,
          )
        }
        userPosition={
          position
        }
      />


      <div className="absolute inset-x-0 bottom-0 z-[500] md:inset-x-auto md:bottom-auto md:left-6 md:top-6">
        <div className="shadow-brand-lg mx-auto w-full max-w-md rounded-t-2xl border border-slate-200/60 bg-card p-6 sm:p-7 md:mx-0 md:max-w-sm md:rounded-2xl">
          <div className="space-y-4">
            <div className="flex flex-col gap-1">
              <div className={`flex items-center justify-between gap-3 ${address.business_name ? "order-2" : ""}`}>
                <span className={address.business_name ? "font-mono text-sm font-medium tracking-tight text-slate-500" : "font-mono text-lg font-semibold tracking-tight text-primary sm:text-xl"}>
                  {address.public_number}
                </span>

                {address.verification_level === "verified" && (
                  <span className="inline-flex items-center gap-1.5 rounded-full bg-success/10 px-3 py-1 text-xs font-medium text-success">
                    <BadgeCheck className="size-3.5" />

                    Vérifiée
                  </span>
                )}
              </div>

              <h1 className="text-display order-1 text-2xl font-bold leading-tight text-foreground">
                {displayName(address)}
              </h1>
            </div>


            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-primary/8 px-3 py-1 text-xs font-medium text-primary">
                {categoryLabel(
                  address.category,
                )}
              </span>

              {address.business_name && address.opening_hours && (() => {
                const state = computeOpenState(address.opening_hours);
                const tone: Record<string, string> = {
                  open: "bg-emerald-100 text-emerald-800",
                  closing: "bg-amber-100 text-amber-800",
                  closed: "bg-red-100 text-red-700",
                  unknown: "bg-slate-100 text-slate-600",
                };
                return state.state === "unknown" ? null : (
                  <span className={`rounded-full px-3 py-1 text-xs font-semibold ${tone[state.state]}`}>{state.label}</span>
                );
              })()}

              {address.business_name && ficheRating && (
                <span className="inline-flex items-center gap-1.5 text-xs text-slate-600">
                  <b className="text-slate-900">{ficheRating.average.toFixed(1)}</b>
                  <Stars value={ficheRating.average} className="size-3.5" />
                  ({ficheRating.count})
                </span>
              )}
            </div>


            <div className="flex items-center gap-2 text-sm">
              <LocateFixed className="size-4 shrink-0 text-accent" />

              {distance ? (
                <span className="text-foreground">
                  À {distance} de
                  votre position
                </span>
              ) : (
                <button
                  type="button"
                  onClick={
                    demanderPosition
                  }
                  className="text-accent underline underline-offset-2"
                >
                  Calculer la
                  distance
                </button>
              )}
            </div>


            {address.access_point_note && (
              <p className="text-sm italic leading-relaxed text-slate-500">
                {
                  address.access_point_note
                }
              </p>
            )}


            {geoError && (
              <p className="text-xs text-destructive">
                {geoError}
              </p>
            )}
          </div>


          <div className="my-6 h-px bg-border" />


          <Button
            asChild
            className="mb-2 h-14 w-full bg-accent text-base font-semibold text-white hover:bg-accent-dark"
          >
            <a
              href={`/viago?to=${encodeURIComponent(address.public_number)}`}
            >
              <Navigation className="size-5" />

              Naviguer avec Viago
            </a>
          </Button>

          <div className="grid grid-cols-2 gap-2">
            <Button
              asChild
              className="h-14 border border-border bg-white text-base font-semibold text-foreground hover:bg-muted"
            >
              <a
                href={mapsUrl}
                target="_blank"
                rel="noreferrer"
                onClick={() => {
                  void logRouteLaunch(
                    address.public_number,
                    "google_maps",
                  ).catch(() => {
                    // La journalisation ne doit
                    // jamais bloquer l'itinéraire.
                  });
                }}
              >
                <Navigation className="size-5" />

                Google Maps
              </a>
            </Button>

            <Button
              asChild
              variant="outline"
              className="h-14 text-base font-semibold"
            >
              <a
                href={wazeUrl}
                target="_blank"
                rel="noreferrer"
                onClick={() => {
                  void logRouteLaunch(
                    address.public_number,
                    "waze",
                  ).catch(() => {
                    // La journalisation ne doit
                    // jamais bloquer l'itinéraire.
                  });
                }}
              >
                <Navigation className="size-5" />

                Waze
              </a>
            </Button>
          </div>


          <div className="mt-3 grid grid-cols-3 gap-2">
            <Button
              variant="outline"
              className="h-11"
              onClick={() =>
                setShareOpen(true)
              }
            >
              <Share2 className="size-4" />

              <span className="hidden sm:inline">
                Partager
              </span>
            </Button>


            <Button
              variant="outline"
              className="h-11"
              onClick={() =>
                setReportOpen(true)
              }
            >
              <Flag className="size-4" />

              <span className="hidden sm:inline">
                Signaler
              </span>
            </Button>


            <Button
              variant="outline"
              className="h-11"
              onClick={
                handleFavorite
              }
              disabled={
                favoriteLoading ||
                favoriteMutating
              }
            >
              <Heart
                className={
                  `size-4 ${
                    favoriteId
                      ? "fill-destructive text-destructive"
                      : ""
                  }`
                }
              />

              <span className="hidden sm:inline">
                Favori
              </span>
            </Button>
          </div>


          {!claimIsMine && (
            <Button
              variant="ghost"
              className="mt-2 h-11 w-full text-sm"
              onClick={() =>
                setClaimOpen(true)
              }
            >
              <ShieldCheck className="size-4" />

              {
                claimStatus === "pending"
                  ? "Demande de réclamation envoyée"
                  : (
                      <>
                        Revendiquer cette
                        adresse
                      </>
                    )
              }
            </Button>
          )}


          {address.business_name && (
            <Button
              variant="ghost"
              className="mt-1 h-11 w-full text-sm"
              onClick={() =>
                setEstablishmentOpen(true)
              }
            >
              <Building2 className="size-4" />

              Voir
              l’établissement
            </Button>
          )}


          {beaconId && (
            <span className="sr-only">
              {beaconId}
            </span>
          )}
        </div>
      </div>


      <ShareSheet
        open={shareOpen}
        onOpenChange={setShareOpen}
        number={address.public_number}
        name={displayName(address)}
      />

      <ReportSheet
        open={reportOpen}
        onOpenChange={setReportOpen}
        beaconId={beaconId}
        number={address.public_number}
      />

      {establishmentOpen && address.business_name && (
        <EstablishmentSheet
          number={address.public_number}
          categoryLabel={categoryLabel(address.category)}
          accessNote={address.access_point_note}
          verified={address.verification_level === "verified"}
          navigateHref={`/viago?to=${encodeURIComponent(address.public_number)}`}
          name={address.business_name}
          phone={address.phone}
          openingHours={address.opening_hours}
          description={address.description}
          coverUrl={address.cover_url}
          onClose={() => setEstablishmentOpen(false)}
        />
      )}

      <ClaimDialog
        open={claimOpen}
        onOpenChange={setClaimOpen}
        number={address.public_number}
        claimStatus={claimStatus}
        isMine={claimIsMine}
        onClaimCreated={() => {
          setClaimStatus(
            "pending",
          );
        }}
      />

      <InstallBanner
        variant="bottom"
      />
    </div>
  );
}