import { apiInterceptors, getUsableModels, queryAdminList } from '@/client/api';
import { useConversationAttention, type ConversationAttention } from '@/hooks/use-conversation-attention';
import { modelOption, resolveModelValue, type ModelOption } from '@/lib/model-runtime';
import { ChatHistoryResponse, DialogueListResponse, IChatDialogueSchema } from '@/types/chat';
import { UserInfoResponse } from '@/types/userinfo';
import { getUserId } from '@/utils';
import { STORAGE_THEME_KEY } from '@/utils/constants/index';
import { MODELS_CHANGED_EVENT } from '@/utils/events';
import { useRequest } from 'ahooks';
import { useSearchParams } from 'next/navigation';
import { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';

type ThemeMode = 'dark' | 'light';

interface IChatContext {
  mode: ThemeMode;
  isContract?: boolean;
  isMenuExpand?: boolean;
  scene: IChatDialogueSchema['chat_mode'] | (string & {});
  chatId: string;
  model: string;
  modelList: string[];
  modelOptions: ModelOption[];
  modelListLoading: boolean;
  dbParam?: string;
  agent: string;
  dialogueList?: DialogueListResponse;
  setAgent?: (val: string) => void;
  setMode: (mode: ThemeMode) => void;
  setModel: (val: string) => void;
  setIsContract: (val: boolean) => void;
  setIsMenuExpand: (val: boolean) => void;
  setDbParam: (val: string) => void;
  currentDialogue?: DialogueListResponse[0];
  history: ChatHistoryResponse;
  setHistory: (val: ChatHistoryResponse) => void;
  docId?: number;
  setDocId: (docId: number) => void;
  // 当前对话信息
  currentDialogInfo: {
    chat_scene: string;
    app_code: string;
  };
  setCurrentDialogInfo: (val: { chat_scene: string; app_code: string }) => void;
  adminList: UserInfoResponse[];
  refreshDialogList?: any;
  refreshModelList?: () => void;
  /** Conversations with an active stream in this client (sidebar badges). */
  runningConvIds: string[];
  setConvRunning: (id: string, running: boolean) => void;
  /** Optimistic sidebar entries for conversations not yet persisted. */
  optimisticConvs: DialogueListResponse;
  addOptimisticConv: (conv: DialogueListResponse[0]) => void;
  dialogueListVersion: number;
  bumpDialogueList: () => void;
  unviewedResults: ConversationAttention;
  markConvCompleted: (id: string, resultId: string) => void;
  markConvViewed: (id: string, resultId: string) => void;
  clearConvAttention: (id: string) => void;
}

function getDefaultTheme(): ThemeMode {
  const theme = localStorage.getItem(STORAGE_THEME_KEY) as ThemeMode;
  if (theme) return theme;
  return window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

const ChatContext = createContext<IChatContext>({
  mode: 'light',
  scene: '',
  chatId: '',
  model: '',
  modelList: [],
  modelOptions: [],
  modelListLoading: true,
  dbParam: undefined,
  dialogueList: [],
  agent: '',
  setAgent: () => {},
  setModel: () => {},
  setIsContract: () => {},
  setIsMenuExpand: () => {},
  setDbParam: () => void 0,
  setMode: () => void 0,
  history: [],
  setHistory: () => {},
  docId: undefined,
  setDocId: () => {},
  currentDialogInfo: {
    chat_scene: '',
    app_code: '',
  },
  setCurrentDialogInfo: () => {},
  adminList: [],
  refreshDialogList: () => {},
  runningConvIds: [],
  setConvRunning: () => {},
  optimisticConvs: [],
  addOptimisticConv: () => {},
  dialogueListVersion: 0,
  bumpDialogueList: () => {},
  unviewedResults: {},
  markConvCompleted: () => {},
  markConvViewed: () => {},
  clearConvAttention: () => {},
});

const ChatContextProvider = ({ children }: { children: React.ReactElement }) => {
  const attention = useConversationAttention(getUserId() || '');
  const searchParams = useSearchParams();
  const chatId = searchParams?.get('id') ?? '';
  const scene = searchParams?.get('scene') ?? '';
  const db_param = searchParams?.get('db_param') ?? '';
  const [isContract, setIsContract] = useState(false);
  const [requestedModel, setModel] = useState('');
  const [isMenuExpand, setIsMenuExpand] = useState<boolean>(scene !== 'chat_dashboard');
  const [dbParam, setDbParam] = useState<string>(db_param);
  const [agent, setAgent] = useState<string>('');
  const [history, setHistory] = useState<ChatHistoryResponse>([]);
  const [docId, setDocId] = useState<number>();
  const [mode, setMode] = useState<ThemeMode>('light');
  // 管理员列表
  const [adminList, setAdminList] = useState<UserInfoResponse[]>([]);

  const [currentDialogInfo, setCurrentDialogInfo] = useState({
    chat_scene: '',
    app_code: '',
  });

  // 获取model
  const { t } = useTranslation();
  const {
    data: deployments,
    loading: modelListLoading,
    refresh: refreshModelList,
  } = useRequest(
    async () => {
      const [, res] = await apiInterceptors(getUsableModels());
      return res ?? [];
    },
    // Model workers register asynchronously after the server starts accepting
    // requests; retry so an early page load still picks up the usable models.
    { retryCount: 5, retryInterval: 3000 },
  );
  const modelOptions = useMemo(() => (deployments ?? []).map(item => modelOption(item, t)), [deployments, t]);
  const modelList = useMemo(
    () => (deployments ?? []).map(item => (typeof item === 'string' ? item : item.id)),
    [deployments],
  );
  const model = resolveModelValue(requestedModel, modelOptions);

  // Refresh the usable model list when models are connected/disconnected or
  // enabled/disabled elsewhere (e.g. the model config page).
  useEffect(() => {
    const handler = () => refreshModelList();
    const storageHandler = (e: StorageEvent) => {
      if (e.key === MODELS_CHANGED_EVENT) handler();
    };
    window.addEventListener(MODELS_CHANGED_EVENT, handler);
    window.addEventListener('storage', storageHandler);
    return () => {
      window.removeEventListener(MODELS_CHANGED_EVENT, handler);
      window.removeEventListener('storage', storageHandler);
    };
  }, [refreshModelList]);

  // 获取管理员列表
  const { run: queryAdminListRun } = useRequest(
    async () => {
      const [, res] = await apiInterceptors(queryAdminList({ role: 'admin' }));
      return res ?? [];
    },
    {
      onSuccess: data => {
        setAdminList(data);
      },
      manual: true,
    },
  );

  useEffect(() => {
    if (getUserId()) {
      queryAdminListRun();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [queryAdminListRun, getUserId()]);

  useEffect(() => {
    setMode(getDefaultTheme());
    try {
      const dialogInfo = JSON.parse(localStorage.getItem('cur_dialog_info') || '');
      setCurrentDialogInfo(dialogInfo);
    } catch {
      setCurrentDialogInfo({
        chat_scene: '',
        app_code: '',
      });
    }
  }, []);

  useEffect(() => {
    if (!modelList.length) return;
    // With provider-aware lists, an ambiguous or missing deployment needs a
    // new selection. Keep the previous fallback for older name-only servers.
    const legacyList = deployments?.every(item => typeof item === 'string');
    if (!model || (legacyList && !modelList.includes(model))) {
      setModel(modelList[0]);
    } else if (model !== requestedModel) {
      setModel(model);
    }
  }, [model, requestedModel, modelList, deployments]);

  const [runningConvIds, setRunningConvIds] = useState<string[]>([]);
  const setConvRunning = useCallback((id: string, running: boolean) => {
    setRunningConvIds(prev => (running ? (prev.includes(id) ? prev : [...prev, id]) : prev.filter(x => x !== id)));
  }, []);
  const [optimisticConvs, setOptimisticConvs] = useState<DialogueListResponse>([]);
  const addOptimisticConv = useCallback((conv: DialogueListResponse[0]) => {
    setOptimisticConvs(prev => (prev.some(x => x.conv_uid === conv.conv_uid) ? prev : [conv, ...prev]));
  }, []);
  const [dialogueListVersion, setDialogueListVersion] = useState(0);
  const bumpDialogueList = useCallback(() => setDialogueListVersion(v => v + 1), []);

  const contextValue = {
    isContract,
    isMenuExpand,
    scene,
    chatId,
    model,
    modelList,
    modelOptions,
    modelListLoading,
    dbParam: dbParam || db_param,
    agent,
    setAgent,
    mode,
    setMode,
    setModel,
    setIsContract,
    setIsMenuExpand,
    setDbParam,
    history,
    setHistory,
    docId,
    setDocId,
    currentDialogInfo,
    setCurrentDialogInfo,
    adminList,
    refreshModelList,
    runningConvIds,
    setConvRunning,
    optimisticConvs,
    addOptimisticConv,
    dialogueListVersion,
    bumpDialogueList,
    ...attention,
  };
  return <ChatContext.Provider value={contextValue}>{children}</ChatContext.Provider>;
};

export { ChatContext, ChatContextProvider };
