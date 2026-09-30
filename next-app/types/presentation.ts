export interface PresentationSlide {
  title: string;
  bullets?: string[];
}

export interface PresentationContent {
  title: string;
  subtitle?: string;
  slides: PresentationSlide[];
}
