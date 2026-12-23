import type { ReactNode } from "react";
import type { Me } from "../account";
import { useAuth } from "../auth";
import { href } from "../router";
import { Loading } from "./States";

/** Shows its children only to a signed-in user; otherwise a link to sign in. */
export function RequireSignIn({ children }: { children: (user: Me) => ReactNode }) {
  const { user } = useAuth();
  if (user === undefined) return <Loading what="your account" />;
  if (user === null) {
    return (
      <div className="page page-narrow">
        <h1>Please sign in</h1>
        <p>
          You need an account for this page. <a href={href.signin}>Sign in</a> or <a href={href.signup}>create an account</a>.
        </p>
      </div>
    );
  }
  return <>{children(user)}</>;
}
