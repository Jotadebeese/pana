export type OrganId =
  | 'brain_ears'
  | 'oral_dental'
  | 'heart_lungs'
  | 'gi_tract'
  | 'urinary_kidneys'
  | 'musculoskeletal';

export type AnatomyLayer = 'inside' | 'outside';
export type CatSex = 'male' | 'female';
export type CatBioSoundId = 'purr' | 'breath_normal' | 'breath_wheeze' | 'heart_cadence';
export type UrgencyLevel = 'monitor' | 'vet_soon' | 'emergency';
export type AppTab = 'anatomy' | 'illnesses' | 'grimace' | 'hydration';

export interface CatAnatomyViewerProps {
  selectedOrgan: OrganId;
  onSelectOrgan: (organ: OrganId) => void;
  onOpenIllnessesForOrgan?: (organ: OrganId) => void;
  catSex: CatSex;
  onChangeSex: (sex: CatSex) => void;
}

export interface HydrationSimulatorProps {
  onInspectUrinary?: () => void;
}

export interface IllnessExplorerProps {
  filterOrgan: OrganId | null;
  onClearOrganFilter: () => void;
  onInspectOrganIn3D: (organ: OrganId) => void;
}

export interface GrimaceScaleProps {
  onJumpToTriage?: () => void;
}
