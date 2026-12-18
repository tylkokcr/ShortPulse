import React from "react";
import { Composition } from "remotion";
import { Ad, DURATION, FPS } from "./Ad";
import type { Lang } from "./copy";

const LANGS: Lang[] = ["en", "tr", "pl"];

export const Root: React.FC = () => (
  <>
    {LANGS.map((lang) => (
      <React.Fragment key={lang}>
        <Composition
          id={`ad-${lang}-vertical`}
          component={Ad}
          durationInFrames={DURATION}
          fps={FPS}
          width={1080}
          height={1920}
          defaultProps={{ lang }}
        />
        <Composition
          id={`ad-${lang}-horizontal`}
          component={Ad}
          durationInFrames={DURATION}
          fps={FPS}
          width={1920}
          height={1080}
          defaultProps={{ lang }}
        />
      </React.Fragment>
    ))}
  </>
);
