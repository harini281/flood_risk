import type { ReactNode } from "react";
import type { Me } from "../account";
import { useAuth } from "../auth";
import { href } from "../router";
import { SceneBand } from "./Scene";
import { Loading } from "./States";

export interface SignedOutIntro {
  /** The page's own heading, the same as when signed in. */
  title: string;
  /** One or two plain sentences: what this page does for you. */
  text: string;
  /** An example of what you get, clearly labelled as an example. */
  example?: ReactNode;
  /** For pages a new account would not open. */
  noSignUp?: boolean;
}

const GENERIC: SignedOutIntro = {
  title: "Please sign in",
  text: "You need a free account for this page.",
};

/**
 * Shows its children only to a signed-in user. Signed out, the page is never blank: it says
 * what the page is for, shows an example, and offers Sign up and Sign in.
 */
export function RequireSignIn({ children, signedOut = GENERIC }: { children: (user: Me) => ReactNode; signedOut?: SignedOutIntro }) {
  const { user } = useAuth();
  if (user === undefined) return <Loading what="your account" />;
  if (user === null) {
    return (
      <div className="page page-narrow signed-out">
        <SceneBand level="Elevated" title={signedOut.title} lead={signedOut.text}>
          {!signedOut.noSignUp && (
            <a className="button" href={href.signup}>
              Sign up free
            </a>
          )}
          <a className={signedOut.noSignUp ? "button" : "button button-secondary"} href={href.signin}>
            Sign in
          </a>
        </SceneBand>
        {signedOut.example && (
          <figure className="example">
            <figcaption>Example, made up for this page</figcaption>
            {signedOut.example}
          </figure>
        )}
      </div>
    );
  }
  return <>{children(user)}</>;
}
