import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Sparkles } from 'lucide-react';
import { Header } from './components/layout/Header';
import { Footer } from './components/layout/Footer';
import { UploadDropzone } from './components/studio/UploadDropzone';
import { ConversionControls } from './components/studio/ConversionControls';
import { ExportModal } from './components/studio/ExportModal';
import { ShareModal } from './components/studio/ShareModal';
import { OutputPanel } from './components/studio/OutputPanel';
import { FeatureHighlights } from './components/studio/FeatureHighlights';
import { SharePage } from './components/share/SharePage';
import { areOptionsEqual } from './constants/presets';
import { useBackendStatus } from './hooks/useBackendStatus';
import {
  DEFAULT_CONVERSION_OPTIONS,
  extractApiErrorMessage,
  isRequestCancelled,
  requestAsciiConversion,
} from './services/api';
import { validateImageFile } from './utils/fileValidation';
import { parseShareIdFromPath } from './utils/shareHelpers';

export default function App() {
  // Lightweight SPA routing for /share/{shareId} without extra dependencies
  const [routeShareId, setRouteShareId] = useState(() => parseShareIdFromPath());

  // Original image state (always preserved separately from generated ASCII output)
  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [uploadError, setUploadError] = useState(null);

  // Customization & generation state
  const [options, setOptions] = useState(DEFAULT_CONVERSION_OPTIONS);
  const [lastAppliedOptions, setLastAppliedOptions] = useState(null);
  const [result, setResult] = useState(null);
  const [isConverting, setIsConverting] = useState(false);
  const [conversionError, setConversionError] = useState(null);

  // Viewport & modal state
  const [viewMode, setViewMode] = useState('side-by-side');
  const [zoom, setZoom] = useState(1);
  const [isExportOpen, setIsExportOpen] = useState(false);
  const [isShareOpen, setIsShareOpen] = useState(false);

  // Concurrency guards prevent race conditions on overlapping requests
  const abortControllerRef = useRef(null);
  const requestIdRef = useRef(0);

  const { status: backendStatus, version: backendVersion, refresh: refreshBackend } =
    useBackendStatus();

  // Keep route state synced with browser back/forward navigation.
  useEffect(() => {
    const handlePopState = () => {
      setRouteShareId(parseShareIdFromPath());
    };
    window.addEventListener('popstate', handlePopState);
    return () => window.removeEventListener('popstate', handlePopState);
  }, []);

  const navigateTo = useCallback((path) => {
    if (window.location.pathname !== path) {
      window.history.pushState({}, '', path);
    }
    setRouteShareId(parseShareIdFromPath(path));
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, []);

  // Revoke object URLs whenever previewUrl changes or on unmount.
  useEffect(() => {
    return () => {
      if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
      }
    };
  }, [previewUrl]);

  // Cancel any in-flight conversion request on unmount.
  useEffect(() => {
    return () => {
      abortControllerRef.current?.abort();
    };
  }, []);

  const cancelPendingRequest = useCallback(() => {
    requestIdRef.current += 1;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
  }, []);

  const handleFileSelect = useCallback(
    (file) => {
      const validation = validateImageFile(file);
      if (!validation.valid) {
        setUploadError(validation.error);
        return;
      }

      cancelPendingRequest();
      setIsConverting(false);
      setUploadError(null);
      setConversionError(null);
      setResult(null);
      setLastAppliedOptions(null);
      setViewMode('side-by-side');
      setZoom(1);
      setIsExportOpen(false);
      setIsShareOpen(false);
      setSelectedFile(file);
      setPreviewUrl(URL.createObjectURL(file));
    },
    [cancelPendingRequest],
  );

  const handleResetWorkspace = useCallback(() => {
    cancelPendingRequest();
    setIsConverting(false);
    setSelectedFile(null);
    setPreviewUrl(null);
    setUploadError(null);
    setConversionError(null);
    setResult(null);
    setLastAppliedOptions(null);
    setViewMode('side-by-side');
    setZoom(1);
    setIsExportOpen(false);
    setIsShareOpen(false);
  }, [cancelPendingRequest]);

  // Controls and presets intentionally update local state only (no auto API requests).
  const handleApplyPreset = useCallback((preset) => {
    setOptions((prev) => ({
      ...prev,
      ...preset.options,
    }));
  }, []);

  const handleResetOptions = useCallback(() => {
    setOptions(DEFAULT_CONVERSION_OPTIONS);
  }, []);

  const handleGenerate = useCallback(async () => {
    if (!selectedFile) return;

    cancelPendingRequest();
    const requestId = requestIdRef.current;
    const controller = new AbortController();
    abortControllerRef.current = controller;

    const snapshotOptions = { ...options };
    setIsConverting(true);
    setConversionError(null);

    try {
      const response = await requestAsciiConversion(selectedFile, snapshotOptions, {
        signal: controller.signal,
      });

      if (requestId !== requestIdRef.current) {
        return;
      }

      if (response?.status === 'success' && response?.ascii_art && response?.image_data_url) {
        setResult(response);
        setLastAppliedOptions(snapshotOptions);
        if (backendStatus !== 'online') {
          refreshBackend();
        }
      } else {
        setConversionError('Received an unexpected response from the conversion API.');
      }
    } catch (error) {
      if (isRequestCancelled(error) || requestId !== requestIdRef.current) {
        return;
      }
      setConversionError(extractApiErrorMessage(error));
      if (!error?.response) {
        refreshBackend();
      }
    } finally {
      if (requestId === requestIdRef.current) {
        abortControllerRef.current = null;
        setIsConverting(false);
      }
    }
  }, [selectedFile, options, cancelPendingRequest, backendStatus, refreshBackend]);

  const hasUnappliedChanges = useMemo(() => {
    if (!lastAppliedOptions) return false;
    return !areOptionsEqual(options, lastAppliedOptions);
  }, [options, lastAppliedOptions]);

  const handleNavigateHome = useCallback(() => navigateTo('/'), [navigateTo]);
  const handleOpenExport = useCallback(() => setIsExportOpen(true), []);
  const handleCloseExport = useCallback(() => setIsExportOpen(false), []);
  const handleOpenShare = useCallback(() => setIsShareOpen(true), []);
  const handleCloseShare = useCallback(() => setIsShareOpen(false), []);

  return (
    <div id="top" className="app-shell">
      <Header
        backendStatus={backendStatus}
        backendVersion={backendVersion}
        onRetryStatus={refreshBackend}
        hasImage={!routeShareId && Boolean(selectedFile)}
        onResetWorkspace={handleResetWorkspace}
        onNavigateHome={handleNavigateHome}
      />

      <main className="main-content">
        <div className="container">
          {routeShareId ? (
            <SharePage
              shareId={routeShareId}
              onNavigateHome={handleNavigateHome}
            />
          ) : !selectedFile || !previewUrl ? (
            <>
              <section className="hero" aria-labelledby="hero-heading">
                <div className="hero-eyebrow">
                  <Sparkles size={13} aria-hidden="true" />
                  <span>PRECISION ASCII PORTRAIT STUDIO</span>
                </div>
                <h1 id="hero-heading" className="hero-title">
                  ASCII Portrait <span className="hero-title-accent">Generator</span>
                </h1>
                <p className="hero-subtitle">
                  Transform any portrait into sculpted monospace art with visual presets,
                  fine tonal controls, interactive comparison, and secure public sharing.
                </p>
              </section>

              <div className="landing-upload">
                <UploadDropzone
                  onFileSelect={handleFileSelect}
                  error={uploadError}
                />
              </div>

              <FeatureHighlights />
            </>
          ) : (
            <div className="editor-workspace">
              <OutputPanel
                file={selectedFile}
                originalUrl={previewUrl}
                result={result}
                isConverting={isConverting}
                error={conversionError}
                viewMode={viewMode}
                onViewModeChange={setViewMode}
                zoom={zoom}
                onZoomChange={setZoom}
                onReplaceFile={handleFileSelect}
                onRemoveFile={handleResetWorkspace}
                onOpenExport={handleOpenExport}
                onOpenShare={handleOpenShare}
              />

              <ConversionControls
                options={options}
                onChange={setOptions}
                onApplyPreset={handleApplyPreset}
                onReset={handleResetOptions}
                onGenerate={handleGenerate}
                disabled={isConverting}
                isConverting={isConverting}
                hasResult={Boolean(result)}
                hasUnappliedChanges={hasUnappliedChanges}
              />
            </div>
          )}
        </div>
      </main>

      <Footer />

      <ExportModal
        isOpen={isExportOpen}
        onClose={handleCloseExport}
        result={result}
        originalFilename={selectedFile?.name}
      />

      <ShareModal
        isOpen={isShareOpen}
        onClose={handleCloseShare}
        result={result}
        originalFilename={selectedFile?.name}
        onNavigate={navigateTo}
      />
    </div>
  );
}
