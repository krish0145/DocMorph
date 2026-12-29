import { Suspense, lazy } from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { MotionConfig } from 'framer-motion';
import { Loader2 } from 'lucide-react';
import { ThemeProvider } from './hooks/useTheme';
import { DeploymentProvider } from './hooks/useDeploymentInfo';
import { ToastProvider } from './components/common/Toast';
import { Navbar } from './components/layout/Navbar';
import { Footer } from './components/layout/Footer';

const HomePage = lazy(() => import('./pages/Home/HomePage'));
const ToolStatusPage = lazy(() => import('./pages/tools/ToolStatusPage'));
const SmartReplacePage = lazy(() => import('./pages/tools/SmartReplacePage'));
const ExtractTextPage = lazy(() => import('./pages/tools/ExtractTextPage'));
const LivePreviewPage = lazy(() => import('./pages/tools/LivePreviewPage'));
const RemovePagesPage = lazy(() => import('./pages/tools/RemovePagesPage'));
const MergePdfPage = lazy(() => import('./pages/tools/MergePdfPage'));
const SplitPdfPage = lazy(() => import('./pages/tools/SplitPdfPage'));
const ConvertFilesPage = lazy(() => import('./pages/tools/ConvertFilesPage'));
const OcrScannerPage = lazy(() => import('./pages/tools/OcrScannerPage'));
const CompressDocumentsPage = lazy(() => import('./pages/tools/CompressDocumentsPage'));
const OrganizeDocumentsPage = lazy(() => import('./pages/tools/OrganizeDocumentsPage'));
const ExtractImagesPage = lazy(() => import('./pages/tools/ExtractImagesPage'));
const AddWatermarkPage = lazy(() => import('./pages/tools/AddWatermarkPage'));
const AboutPage = lazy(() => import('./pages/About/AboutPage'));
const PrivacyPage = lazy(() => import('./pages/Privacy/PrivacyPage'));

function RouteLoader() {
  return (
    <div className="flex min-h-[50vh] items-center justify-center">
      <Loader2 className="h-6 w-6 animate-spin text-dm-accent" aria-label="Loading page" />
    </div>
  );
}

export default function App() {
  return (
    <MotionConfig reducedMotion="user">
      <ThemeProvider>
        <DeploymentProvider>
          <ToastProvider>
          <BrowserRouter>
            <div className="flex min-h-screen flex-col bg-dm-bg text-dm-primary">
              <a
                href="#main-content"
                className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-dm-accent focus:px-4 focus:py-2 focus:text-sm focus:font-semibold focus:text-white"
              >
                Skip to main content
              </a>
              <Navbar />
              <main id="main-content" className="flex-1">
                <Suspense fallback={<RouteLoader />}>
                  <Routes>
                    <Route path="/" element={<HomePage />} />
                    <Route path="/tools/smart-replace" element={<SmartReplacePage />} />
                    <Route path="/tools/extract-text" element={<ExtractTextPage />} />
                    <Route path="/tools/live-preview" element={<LivePreviewPage />} />
                    <Route path="/tools/remove-pages" element={<RemovePagesPage />} />
                    <Route path="/tools/merge-pdf" element={<MergePdfPage />} />
                    <Route path="/tools/split-pdf" element={<SplitPdfPage />} />
                    <Route path="/tools/convert-files" element={<ConvertFilesPage />} />
                    <Route path="/tools/ocr-scanner" element={<OcrScannerPage />} />
                    <Route path="/tools/compress-pdf" element={<CompressDocumentsPage />} />
                    <Route path="/tools/organize-pdf" element={<OrganizeDocumentsPage />} />
                    <Route path="/tools/extract-images" element={<ExtractImagesPage />} />
                    <Route path="/tools/add-watermark" element={<AddWatermarkPage />} />
                    <Route path="/tools/:toolId" element={<ToolStatusPage />} />
                    <Route path="/about" element={<AboutPage />} />
                    <Route path="/privacy" element={<PrivacyPage />} />
                    <Route path="*" element={<HomePage />} />
                  </Routes>
                </Suspense>
              </main>
              <Footer />
            </div>
          </BrowserRouter>
        </ToastProvider>
        </DeploymentProvider>
      </ThemeProvider>
    </MotionConfig>
  );
}
