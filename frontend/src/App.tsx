import { lazy, Suspense } from "react";
import { Route, Routes } from "react-router";
import { Layout } from "./components/Layout";
import { Card, Loading } from "./components/ui";
import { useAuth } from "./lib/useAuth";
import Home from "./pages/Home";
import Landing from "./pages/Landing";
import SignIn from "./pages/SignIn";

// Screens other than Home load on first visit, which keeps the first page fast on mobile data.
const Spending = lazy(() => import("./pages/Spending"));
const Patterns = lazy(() => import("./pages/Patterns"));
const Future = lazy(() => import("./pages/Future"));
const Transactions = lazy(() => import("./pages/Transactions"));
const Upload = lazy(() => import("./pages/Upload"));
const Account = lazy(() => import("./pages/Account"));
const Ask = lazy(() => import("./pages/Ask"));
const Search = lazy(() => import("./pages/Search"));

function NotFound() {
  return (
    <Card>
      <h1 className="text-2xl font-bold">This page does not exist</h1>
      <p className="mt-1 text-muted">Use the menu to go to another screen.</p>
    </Card>
  );
}

export default function App() {
  const auth = useAuth();
  if (auth.loading) return <Loading label="Checking sign-in" />;
  if (auth.mode === "supabase" && !auth.session) {
    return (
      <Routes>
        <Route path="/sign-in" element={<SignIn />} />
        <Route path="*" element={<Landing />} />
      </Routes>
    );
  }
  return (
    <Routes>
      {/* In local mode there is no sign-in, so the front page is only shown here, to preview it. */}
      <Route path="/welcome" element={<Landing />} />
      <Route path="*" element={<SignedIn />} />
    </Routes>
  );
}

function SignedIn() {
  return (
    <Layout>
      <Suspense fallback={<Loading />}>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/spending" element={<Spending />} />
          <Route path="/patterns" element={<Patterns />} />
          <Route path="/future" element={<Future />} />
          <Route path="/transactions" element={<Transactions />} />
          <Route path="/ask" element={<Ask />} />
          <Route path="/search" element={<Search />} />
          <Route path="/upload" element={<Upload />} />
          <Route path="/account" element={<Account />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </Suspense>
    </Layout>
  );
}
