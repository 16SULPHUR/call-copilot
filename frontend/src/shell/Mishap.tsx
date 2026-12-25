// If one page breaks because of a mistake in our code, only that page is replaced by a message.
// Without this, React would clear the whole screen, in the middle of a call.
//
// React can do this only with a class. It is the one place where we need one.

import { Component, type ReactNode } from "react";

type Props = { children: ReactNode };

export class Mishap extends Component<Props, { broken: boolean }> {
  override state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  override render() {
    if (!this.state.broken) return this.props.children;
    return (
      <div className="page">
        <h1>This page broke</h1>
        <p className="lead">That is our mistake, not yours. Everything you saved is safe.</p>
        <button type="button" className="main" onClick={() => location.reload()}>
          Load it again
        </button>
      </div>
    );
  }
}
