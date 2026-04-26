import { useEffect, useState } from "react";

type PipedriveContext = {
  user?: {
    id?: string | number;
    email?: string;
    name?: string;
  };
  company?: {
    id?: string | number;
    name?: string;
  };
};

type PipedriveState = {
  loading: boolean;
  context: PipedriveContext | null;
  isInsidePipedrive: boolean;
};

export function usePipedrive(): PipedriveState {
  const [state, setState] = useState<PipedriveState>({
    loading: true,
    context: null,
    isInsidePipedrive: false
  });

  useEffect(() => {
    const sdk = (window as Window & { AppExtensionsSDK?: { initialize?: () => Promise<PipedriveContext> } }).AppExtensionsSDK;

    if (!sdk?.initialize) {
      setState({ loading: false, context: null, isInsidePipedrive: false });
      return;
    }

    sdk
      .initialize()
      .then((context) => {
        setState({ loading: false, context, isInsidePipedrive: true });
      })
      .catch(() => {
        setState({ loading: false, context: null, isInsidePipedrive: false });
      });
  }, []);

  return state;
}
