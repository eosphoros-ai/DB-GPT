-- DB-GPT v0.8.3 metadata schema
-- You can change `dbgpt` to your actual metadata database name in your `.env` file
-- eg. `LOCAL_DB_NAME=dbgpt`

CREATE
DATABASE IF NOT EXISTS dbgpt;
use dbgpt;

-- For alembic migration tool
CREATE TABLE IF NOT EXISTS `alembic_version`
(
    version_num VARCHAR(32) NOT NULL,
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
) DEFAULT CHARSET=utf8mb4 ;

CREATE TABLE IF NOT EXISTS `knowledge_space`
(
    `id`           int          NOT NULL AUTO_INCREMENT COMMENT 'auto increment id',
    `name`         varchar(100) NOT NULL COMMENT 'knowledge space name',
    `vector_type`  varchar(50)  NOT NULL COMMENT 'vector type',
    `domain_type`  varchar(50)  NOT NULL COMMENT 'domain type',
    `desc`         varchar(500) NOT NULL COMMENT 'description',
    `owner`        varchar(100) DEFAULT NULL COMMENT 'owner',
    `context`      TEXT         DEFAULT NULL COMMENT 'context argument',
    `index_methods` varchar(500) DEFAULT NULL COMMENT 'JSON string of index methods',
    `gmt_created`  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified` TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    PRIMARY KEY (`id`),
    KEY            `idx_name` (`name`) COMMENT 'index:idx_name'
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT='knowledge space table';

CREATE TABLE IF NOT EXISTS `knowledge_document`
(
    `id`           int          NOT NULL AUTO_INCREMENT COMMENT 'auto increment id',
    `doc_name`     varchar(100) NOT NULL COMMENT 'document path name',
    `doc_type`     varchar(50)  NOT NULL COMMENT 'doc type',
    `doc_token`    varchar(100) NULL COMMENT 'doc token',
    `space`        varchar(50)  NOT NULL COMMENT 'knowledge space',
    `chunk_size`   int          NOT NULL COMMENT 'chunk size',
    `last_sync`    TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'last sync time',
    `status`       varchar(50)  NOT NULL COMMENT 'status TODO,RUNNING,FAILED,FINISHED',
    `content`      LONGTEXT     NOT NULL COMMENT 'knowledge embedding sync result',
    `result`       TEXT NULL COMMENT 'knowledge content',
    `questions`    TEXT NULL COMMENT 'document related questions',
    `vector_ids`   LONGTEXT NULL COMMENT 'vector_ids',
    `summary`      LONGTEXT NULL COMMENT 'knowledge summary',
    `gmt_created`  TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    PRIMARY KEY (`id`),
    KEY            `idx_doc_name` (`doc_name`) COMMENT 'index:idx_doc_name'
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT='knowledge document table';

CREATE TABLE IF NOT EXISTS `document_chunk`
(
    `id`           int          NOT NULL AUTO_INCREMENT COMMENT 'auto increment id',
    `doc_name`     varchar(100) NOT NULL COMMENT 'document path name',
    `doc_type`     varchar(50)  NOT NULL COMMENT 'doc type',
    `document_id`  int          NOT NULL COMMENT 'document parent id',
    `content`      longtext     NOT NULL COMMENT 'chunk content',
    `questions`    text         NULL COMMENT 'chunk related questions',
    `meta_info`    text NOT NULL COMMENT 'metadata info',
    `gmt_created`  timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    PRIMARY KEY (`id`),
    KEY            `idx_document_id` (`document_id`) COMMENT 'index:document_id'
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT='knowledge document chunk detail';


CREATE TABLE IF NOT EXISTS `connect_config`
(
    `id`       int          NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
    `db_type`  varchar(255) NOT NULL COMMENT 'db type',
    `db_name`  varchar(255) NOT NULL COMMENT 'db name',
    `db_path`  varchar(255) DEFAULT NULL COMMENT 'file db path',
    `db_host`  varchar(255) DEFAULT NULL COMMENT 'db connect host(not file db)',
    `db_port`  varchar(255) DEFAULT NULL COMMENT 'db cnnect port(not file db)',
    `db_user`  varchar(255) DEFAULT NULL COMMENT 'db user',
    `db_pwd`   varchar(255) DEFAULT NULL COMMENT 'db password',
    `comment`  text COMMENT 'db comment',
    `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
    `user_name`  varchar(255) DEFAULT NULL COMMENT 'user name',
    `user_id`  varchar(255) DEFAULT NULL COMMENT 'user id',
    `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
    `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
    `ext_config` text COMMENT 'Extended configuration, json format',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_db` (`db_name`),
    KEY        `idx_q_db_type` (`db_type`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT 'Connection confi';

CREATE TABLE IF NOT EXISTS `chat_history`
(
    `id`        int                                     NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
    `conv_uid`  varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Conversation record unique id',
    `chat_mode` varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Conversation scene mode',
    `summary`   longtext COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Conversation record summary',
    `user_name` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'interlocutor',
    `messages`  text COLLATE utf8mb4_unicode_ci COMMENT 'Conversation details',
    `message_ids` text COLLATE utf8mb4_unicode_ci COMMENT 'Message id list, split by comma',
    `app_code` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'App unique code',
    `sys_code`  varchar(128)                            DEFAULT NULL COMMENT 'System code',
    `gmt_created`  timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    UNIQUE KEY `conv_uid` (`conv_uid`),
    PRIMARY KEY (`id`),
    KEY `idx_chat_his_app_code` (`app_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT 'Chat history';

CREATE TABLE IF NOT EXISTS `chat_history_message`
(
  `trace_id` varchar(128) DEFAULT NULL,
  KEY `ix_chat_history_message_trace_id` (`trace_id`),
    `id`             int                                     NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
    `conv_uid`       varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'Conversation record unique id',
    `index`          int                                     NOT NULL COMMENT 'Message index',
    `round_index`    int                                     NOT NULL COMMENT 'Round of conversation',
    `message_detail` longtext COLLATE utf8mb4_unicode_ci COMMENT 'Message details, json format',
    `gmt_created`  timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified` timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    UNIQUE KEY `message_uid_index` (`conv_uid`, `index`),
    PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT 'Chat history message';


CREATE TABLE IF NOT EXISTS `chat_feed_back`
(
    `id`              bigint(20) NOT NULL AUTO_INCREMENT,
    `conv_uid`        varchar(128) DEFAULT NULL COMMENT 'Conversation ID',
    `conv_index`      int(4) DEFAULT NULL COMMENT 'Round of conversation',
    `score`           int(1) DEFAULT NULL COMMENT 'Score of user',
    `ques_type`       varchar(32)  DEFAULT NULL COMMENT 'User question category',
    `question`        longtext     DEFAULT NULL COMMENT 'User question',
    `knowledge_space` varchar(128) DEFAULT NULL COMMENT 'Knowledge space name',
    `messages`        longtext     DEFAULT NULL COMMENT 'The details of user feedback',
    `message_id`      varchar(255)  NULL COMMENT 'Message id',
    `feedback_type`   varchar(50)  NULL COMMENT 'Feedback type like or unlike',
    `reason_types`    varchar(255)  NULL COMMENT 'Feedback reason categories',
    `remark`          text          NULL COMMENT 'Feedback remark',
    `user_code`       varchar(128)  NULL COMMENT 'User code',
    `user_name`       varchar(128) DEFAULT NULL COMMENT 'User name',
    `gmt_created`     timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified`    timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    PRIMARY KEY (`id`),
    UNIQUE KEY `uk_conv` (`conv_uid`,`conv_index`),
    KEY               `idx_conv` (`conv_uid`,`conv_index`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT='User feedback table';


CREATE TABLE IF NOT EXISTS `my_plugin`
(
    `id`          int                                     NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
    `tenant`      varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'user tenant',
    `user_code`   varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'user code',
    `user_name`   varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'user name',
    `name`        varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'plugin name',
    `file_name`   varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'plugin package file name',
    `type`        varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin type',
    `version`     varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin version',
    `use_count`   int                                     DEFAULT NULL COMMENT 'plugin total use count',
    `succ_count`  int                                     DEFAULT NULL COMMENT 'plugin total success count',
    `sys_code`    varchar(128)                            DEFAULT NULL COMMENT 'System code',
    `gmt_created` TIMESTAMP                               DEFAULT CURRENT_TIMESTAMP COMMENT 'plugin install time',
    PRIMARY KEY (`id`),
    UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User plugin table';

CREATE TABLE IF NOT EXISTS `plugin_hub`
(
    `id`              int                                     NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
    `name`            varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'plugin name',
    `description`     varchar(255) COLLATE utf8mb4_unicode_ci NOT NULL COMMENT 'plugin description',
    `author`          varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin author',
    `email`           varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin author email',
    `type`            varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin type',
    `version`         varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin version',
    `storage_channel` varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin storage channel',
    `storage_url`     varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin download url',
    `download_param`  varchar(255) COLLATE utf8mb4_unicode_ci DEFAULT NULL COMMENT 'plugin download param',
    `gmt_created`     TIMESTAMP                               DEFAULT CURRENT_TIMESTAMP COMMENT 'plugin upload time',
    `installed`       int                                     DEFAULT NULL COMMENT 'plugin already installed count',
    PRIMARY KEY (`id`),
    UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Plugin Hub table';


CREATE TABLE IF NOT EXISTS `prompt_manage`
(
    `id`             int(11) NOT NULL AUTO_INCREMENT,
    `chat_scene`     varchar(100) DEFAULT NULL COMMENT 'Chat scene',
    `sub_chat_scene` varchar(100) DEFAULT NULL COMMENT 'Sub chat scene',
    `prompt_type`    varchar(100) DEFAULT NULL COMMENT 'Prompt type: common or private',
    `prompt_name`    varchar(256) DEFAULT NULL COMMENT 'prompt name',
    `prompt_code`    varchar(256) DEFAULT NULL COMMENT 'prompt code',
    `content`        longtext COMMENT 'Prompt content',
    `input_variables` varchar(1024) DEFAULT NULL COMMENT 'Prompt input variables(split by comma))',
    `response_schema` text  DEFAULT NULL COMMENT 'Prompt response schema',
    `model` varchar(128) DEFAULT NULL COMMENT 'Prompt model name(we can use different models for different prompt)',
    `prompt_language` varchar(32) DEFAULT NULL COMMENT 'Prompt language(eg:en, zh-cn)',
    `prompt_format` varchar(32) DEFAULT 'f-string' COMMENT 'Prompt format(eg: f-string, jinja2)',
    `prompt_desc`    varchar(512) DEFAULT NULL COMMENT 'Prompt description',
    `user_code`     varchar(128) DEFAULT NULL COMMENT 'User code',
    `user_name`      varchar(128) DEFAULT NULL COMMENT 'User name',
    `sys_code`       varchar(128)                            DEFAULT NULL COMMENT 'System code',
    `gmt_created`    timestamp NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'created time',
    `gmt_modified`   timestamp NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
    PRIMARY KEY (`id`),
    UNIQUE KEY `prompt_name_uiq` (`prompt_name`, `sys_code`, `prompt_language`, `model`),
    KEY              `gmt_created_idx` (`gmt_created`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Prompt management table';



 CREATE TABLE IF NOT EXISTS `gpts_conversations` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `conv_id` varchar(255) NOT NULL COMMENT 'The unique id of the conversation record',
  `user_goal` text NOT NULL COMMENT 'User''s goals content',
  `gpts_name` varchar(255) NOT NULL COMMENT 'The gpts name',
  `state` varchar(255) DEFAULT NULL COMMENT 'The gpts state',
  `max_auto_reply_round` int(11) NOT NULL COMMENT 'max auto reply round',
  `auto_reply_count` int(11) NOT NULL COMMENT 'auto reply count',
  `user_code` varchar(255) DEFAULT NULL COMMENT 'user code',
  `sys_code` varchar(255) DEFAULT NULL COMMENT 'system app ',
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  `team_mode` varchar(255) NULL COMMENT 'agent team work mode',

  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_gpts_conversations` (`conv_id`),
  KEY `idx_gpts_name` (`gpts_name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT="gpt conversations";

CREATE TABLE IF NOT EXISTS `gpts_instance` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `gpts_name` varchar(255) NOT NULL COMMENT 'Current AI assistant name',
  `gpts_describe` varchar(2255) NOT NULL COMMENT 'Current AI assistant describe',
  `resource_db` text COMMENT 'List of structured database names contained in the current gpts',
  `resource_internet` text COMMENT 'Is it possible to retrieve information from the internet',
  `resource_knowledge` text COMMENT 'List of unstructured database names contained in the current gpts',
  `gpts_agents` varchar(1000) DEFAULT NULL COMMENT 'List of agents names contained in the current gpts',
  `gpts_models` varchar(1000) DEFAULT NULL COMMENT 'List of llm model names contained in the current gpts',
  `language` varchar(100) DEFAULT NULL COMMENT 'gpts language',
  `user_code` varchar(255) NOT NULL COMMENT 'user code',
  `sys_code` varchar(255) DEFAULT NULL COMMENT 'system app code',
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  `team_mode` varchar(255) NOT NULL COMMENT 'Team work mode',
  `is_sustainable` tinyint(1) NOT NULL COMMENT 'Applications for sustainable dialogue',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_gpts` (`gpts_name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT="gpts instance";

CREATE TABLE `gpts_messages` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `conv_id` varchar(255) NOT NULL COMMENT 'The unique id of the conversation record',
  `sender` varchar(255) NOT NULL COMMENT 'Who speaking in the current conversation turn',
  `receiver` varchar(255) NOT NULL COMMENT 'Who receive message in the current conversation turn',
  `model_name` varchar(255) DEFAULT NULL COMMENT 'message generate model',
  `rounds` int(11) NOT NULL COMMENT 'dialogue turns',
  `is_success` int(4)  NULL DEFAULT 0 COMMENT 'agent message is success',
  `app_code` varchar(255) NOT NULL COMMENT 'Current AI assistant code',
  `app_name` varchar(255) NOT NULL COMMENT 'Current AI assistant name',
  `content` longtext COMMENT 'Content of the speech',
  `current_goal` text COMMENT 'The target corresponding to the current message',
  `context` text COMMENT 'Current conversation context',
  `review_info` text COMMENT 'Current conversation review info',
  `action_report` longtext COMMENT 'Current conversation action report',
  `resource_info` text DEFAULT NULL  COMMENT 'Current conversation resource info',
  `role` varchar(255) DEFAULT NULL COMMENT 'The role of the current message content',
  `trace_id` varchar(64) DEFAULT NULL,
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  PRIMARY KEY (`id`),
  KEY `ix_gpts_messages_trace_id` (`trace_id`),
  KEY `idx_q_messages` (`conv_id`,`rounds`,`sender`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT="gpts message";


CREATE TABLE `gpts_plans` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `conv_id` varchar(255) NOT NULL COMMENT 'The unique id of the conversation record',
  `sub_task_num` int(11) NOT NULL COMMENT 'Subtask number',
  `sub_task_title` varchar(255) NOT NULL COMMENT 'subtask title',
  `sub_task_content` text NOT NULL COMMENT 'subtask content',
  `sub_task_agent` varchar(255) DEFAULT NULL COMMENT 'Available agents corresponding to subtasks',
  `resource_name` varchar(255) DEFAULT NULL COMMENT 'resource name',
  `rely` varchar(255) DEFAULT NULL COMMENT 'Subtask dependencies，like: 1,2,3',
  `agent_model` varchar(255) DEFAULT NULL COMMENT 'LLM model used by subtask processing agents',
  `retry_times` int(11) DEFAULT NULL COMMENT 'number of retries',
  `max_retry_times` int(11) DEFAULT NULL COMMENT 'Maximum number of retries',
  `state` varchar(255) DEFAULT NULL COMMENT 'subtask status',
  `result` longtext COMMENT 'subtask result',
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_sub_task` (`conv_id`,`sub_task_num`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT="gpt plan";

-- dbgpt.dbgpt_serve_flow definition
CREATE TABLE `dbgpt_serve_flow` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `uid` varchar(128) NOT NULL COMMENT 'Unique id',
  `dag_id` varchar(128) DEFAULT NULL COMMENT 'DAG id',
  `name` varchar(128) DEFAULT NULL COMMENT 'Flow name',
  `flow_data` longtext COMMENT 'Flow data, JSON format',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` datetime DEFAULT NULL COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT NULL COMMENT 'Record update time',
  `flow_category` varchar(64) DEFAULT NULL COMMENT 'Flow category',
  `description` varchar(512) DEFAULT NULL COMMENT 'Flow description',
  `state` varchar(32) DEFAULT NULL COMMENT 'Flow state',
  `error_message` varchar(512) NULL comment 'Error message',
  `source` varchar(64) DEFAULT NULL COMMENT 'Flow source',
  `source_url` varchar(512) DEFAULT NULL COMMENT 'Flow source url',
  `version` varchar(32) DEFAULT NULL COMMENT 'Flow version',
  `define_type` varchar(32) null comment 'Flow define type(json or python)',
  `label` varchar(128) DEFAULT NULL COMMENT 'Flow label',
  `editable` int DEFAULT NULL COMMENT 'Editable, 0: editable, 1: not editable',
  `variables` text DEFAULT NULL COMMENT 'Flow variables, JSON format',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_uid` (`uid`),
  KEY `ix_dbgpt_serve_flow_sys_code` (`sys_code`),
  KEY `ix_dbgpt_serve_flow_uid` (`uid`),
  KEY `ix_dbgpt_serve_flow_dag_id` (`dag_id`),
  KEY `ix_dbgpt_serve_flow_user_name` (`user_name`),
  KEY `ix_dbgpt_serve_flow_name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- dbgpt.dbgpt_serve_file definition
CREATE TABLE `dbgpt_serve_file` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `bucket` varchar(255) NOT NULL COMMENT 'Bucket name',
  `file_id` varchar(255) NOT NULL COMMENT 'File id',
  `file_name` varchar(256) NOT NULL COMMENT 'File name',
  `file_size` int DEFAULT NULL COMMENT 'File size',
  `storage_type` varchar(32) NOT NULL COMMENT 'Storage type',
  `storage_path` varchar(512) NOT NULL COMMENT 'Storage path',
  `uri` varchar(512) NOT NULL COMMENT 'File URI',
  `custom_metadata` text DEFAULT NULL COMMENT 'Custom metadata, JSON format',
  `file_hash` varchar(128) DEFAULT NULL COMMENT 'File hash',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_bucket_file_id` (`bucket`, `file_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- dbgpt.dbgpt_serve_variables definition
CREATE TABLE `dbgpt_serve_variables` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `key` varchar(128) NOT NULL COMMENT 'Variable key',
  `name` varchar(128) DEFAULT NULL COMMENT 'Variable name',
  `label` varchar(128) DEFAULT NULL COMMENT 'Variable label',
  `value` text DEFAULT NULL COMMENT 'Variable value, JSON format',
  `value_type` varchar(32) DEFAULT NULL COMMENT 'Variable value type(string, int, float, bool)',
  `category` varchar(32) DEFAULT 'common' COMMENT 'Variable category(common or secret)',
  `encryption_method` varchar(32) DEFAULT NULL COMMENT 'Variable encryption method(fernet, simple, rsa, aes)',
  `salt` varchar(128) DEFAULT NULL COMMENT 'Variable salt',
  `scope` varchar(32) DEFAULT 'global' COMMENT 'Variable scope(global,flow,app,agent,datasource,flow_priv,agent_priv, ""etc)',
  `scope_key` varchar(256) DEFAULT NULL COMMENT 'Variable scope key, default is empty, for scope is "flow_priv", the scope_key is dag id of flow',
  `enabled` int DEFAULT 1 COMMENT 'Variable enabled, 0: disabled, 1: enabled',
  `description` text DEFAULT NULL COMMENT 'Variable description',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  KEY `ix_your_table_name_key` (`key`),
  KEY `ix_your_table_name_name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `dbgpt_serve_model` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `host` varchar(255) NOT NULL COMMENT 'The model worker host',
  `port` int NOT NULL COMMENT 'The model worker port',
  `model` varchar(255) NOT NULL COMMENT 'The model name',
  `provider` varchar(255) NOT NULL COMMENT 'The model provider',
  `worker_type` varchar(255) NOT NULL COMMENT 'The worker type',
  `params` text NOT NULL COMMENT 'The model parameters, JSON format',
  `enabled` int DEFAULT 1 COMMENT 'Whether the model is enabled, if it is enabled, it will be started when the system starts, 1 is enabled, 0 is disabled',
  `worker_name` varchar(255) DEFAULT NULL COMMENT 'The worker name',
  `description` text DEFAULT NULL COMMENT 'The model description',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  KEY `idx_user_name` (`user_name`),
  KEY `idx_sys_code` (`sys_code`),
  UNIQUE KEY `uk_model_provider_type` (`model`, `provider`, `worker_type`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Model persistence table';

CREATE TABLE IF NOT EXISTS `dbgpt_serve_model_provider_config` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `provider` varchar(255) NOT NULL COMMENT 'The provider id',
  `label` varchar(255) DEFAULT NULL COMMENT 'The display name',
  `api_key` text DEFAULT NULL COMMENT 'The API key of the provider',
  `api_base` varchar(512) DEFAULT NULL COMMENT 'The API base url',
  `enabled_models` text DEFAULT NULL COMMENT 'JSON encoded list of enabled model names',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_provider_config_provider` (`provider`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Model provider configuration table';

-- dbgpt.gpts_app definition
CREATE TABLE `gpts_app` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `app_code` varchar(255) NOT NULL COMMENT 'Current AI assistant code',
  `app_name` varchar(255) NOT NULL COMMENT 'Current AI assistant name',
  `app_describe` varchar(2255) NOT NULL COMMENT 'Current AI assistant describe',
  `language` varchar(100) NOT NULL COMMENT 'gpts language',
  `team_mode` varchar(255) NOT NULL COMMENT 'Team work mode',
  `team_context` text COMMENT 'The execution logic and team member content that teams with different working modes rely on',
  `user_code` varchar(255) DEFAULT NULL COMMENT 'user code',
  `sys_code` varchar(255) DEFAULT NULL COMMENT 'system app code',
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  `icon` varchar(1024) DEFAULT NULL COMMENT 'app icon, url',
  `published` varchar(64) DEFAULT 'false' COMMENT 'Has it been published?',
  `param_need` text DEFAULT NULL COMMENT 'Parameter information supported by the application',
  `admins` text DEFAULT NULL COMMENT 'administrator',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_gpts_app` (`app_name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE `gpts_app_collection` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `app_code` varchar(255) NOT NULL COMMENT 'Current AI assistant code',
  `user_code` int(11) NOT NULL COMMENT 'user code',
  `sys_code` varchar(255) NULL COMMENT 'system app code',
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  PRIMARY KEY (`id`),
  KEY `idx_app_code` (`app_code`),
  KEY `idx_user_code` (`user_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT="gpt collections";

-- dbgpt.gpts_app_detail definition
CREATE TABLE `gpts_app_detail` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `app_code` varchar(255) NOT NULL COMMENT 'Current AI assistant code',
  `app_name` varchar(255) NOT NULL COMMENT 'Current AI assistant name',
  `agent_name` varchar(255) NOT NULL COMMENT ' Agent name',
  `node_id` varchar(255) NOT NULL COMMENT 'Current AI assistant Agent Node id',
  `resources` text COMMENT 'Agent bind  resource',
  `prompt_template` text COMMENT 'Agent bind  template',
  `llm_strategy` varchar(25) DEFAULT NULL COMMENT 'Agent use llm strategy',
  `llm_strategy_value` text COMMENT 'Agent use llm strategy value',
  `created_at` datetime DEFAULT NULL COMMENT 'create time',
  `updated_at` datetime DEFAULT NULL COMMENT 'last update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_gpts_app_agent_node` (`app_name`,`agent_name`,`node_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;


-- For deploy model cluster of DB-GPT(StorageModelRegistry)
CREATE TABLE IF NOT EXISTS `dbgpt_cluster_registry_instance` (
  `id` int(11) NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `model_name` varchar(128) NOT NULL COMMENT 'Model name',
  `host` varchar(128) NOT NULL COMMENT 'Host of the model',
  `port` int(11) NOT NULL COMMENT 'Port of the model',
  `weight` float DEFAULT 1.0 COMMENT 'Weight of the model',
  `check_healthy` tinyint(1) DEFAULT 1 COMMENT 'Whether to check the health of the model',
  `healthy` tinyint(1) DEFAULT 0 COMMENT 'Whether the model is healthy',
  `enabled` tinyint(1) DEFAULT 1 COMMENT 'Whether the model is enabled',
  `prompt_template` varchar(128) DEFAULT NULL COMMENT 'Prompt template for the model instance',
  `provider_info` json DEFAULT NULL COMMENT 'Provider display name and host',
  `last_heartbeat` datetime DEFAULT NULL COMMENT 'Last heartbeat time of the model instance',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_model_instance` (`model_name`, `host`, `port`, `sys_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT='Cluster model instance table, for registering and managing model instances';

-- dbgpt.recommend_question definition
CREATE TABLE `recommend_question` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `gmt_create` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'create time',
  `gmt_modified` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'last update time',
  `app_code` varchar(255) NOT NULL COMMENT 'Current AI assistant code',
  `question` text DEFAULT NULL COMMENT 'question',
  `user_code` varchar(255) NOT NULL COMMENT 'user code',
  `sys_code` varchar(255) NULL COMMENT 'system app code',
  `valid` varchar(10) DEFAULT 'true' COMMENT 'is it effective，true/false',
  `chat_mode` varchar(255) DEFAULT NULL COMMENT 'Conversation scene mode，chat_knowledge...',
  `params` text DEFAULT NULL COMMENT 'question param',
  `is_hot_question` varchar(10) DEFAULT 'false' COMMENT 'Is it a popular recommendation question?',
  PRIMARY KEY (`id`),
  KEY `idx_rec_q_app_code` (`app_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT="AI application related recommendation issues";

-- dbgpt.user_recent_apps definition
CREATE TABLE `user_recent_apps` (
  `id` bigint(20) unsigned NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `gmt_create` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'create time',
  `gmt_modified` timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'last update time',
  `app_code` varchar(255) NOT NULL COMMENT 'AI assistant code',
  `last_accessed` timestamp NULL DEFAULT NULL COMMENT 'User recent usage time',
  `user_code` varchar(255) DEFAULT NULL COMMENT 'user code',
  `sys_code` varchar(255) DEFAULT NULL COMMENT 'system app code',
  PRIMARY KEY (`id`),
  KEY `idx_user_r_app_code` (`app_code`),
  KEY `idx_last_accessed` (`last_accessed`),
  KEY `idx_user_code` (`user_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='User recently used apps';

-- dbgpt.dbgpt_serve_dbgpts_my definition
CREATE TABLE `dbgpt_serve_dbgpts_my` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `name` varchar(255)  NOT NULL COMMENT 'plugin name',
  `user_code` varchar(255)  DEFAULT NULL COMMENT 'user code',
  `user_name` varchar(255)  DEFAULT NULL COMMENT 'user name',
  `file_name` varchar(255)  NOT NULL COMMENT 'plugin package file name',
  `type` varchar(255)  DEFAULT NULL COMMENT 'plugin type',
  `version` varchar(255)  DEFAULT NULL COMMENT 'plugin version',
  `use_count` int DEFAULT NULL COMMENT 'plugin total use count',
  `succ_count` int DEFAULT NULL COMMENT 'plugin total success count',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'plugin install time',
  `gmt_modified` TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`, `user_name`),
  KEY `ix_my_plugin_sys_code` (`sys_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- dbgpt.dbgpt_serve_dbgpts_hub definition
CREATE TABLE `dbgpt_serve_dbgpts_hub` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `name` varchar(255) NOT NULL COMMENT 'plugin name',
  `description` varchar(255)  NULL COMMENT 'plugin description',
  `author` varchar(255) DEFAULT NULL COMMENT 'plugin author',
  `email` varchar(255) DEFAULT NULL COMMENT 'plugin author email',
  `type` varchar(255) DEFAULT NULL COMMENT 'plugin type',
  `version` varchar(255) DEFAULT NULL COMMENT 'plugin version',
  `storage_channel` varchar(255) DEFAULT NULL COMMENT 'plugin storage channel',
  `storage_url` varchar(255) DEFAULT NULL COMMENT 'plugin download url',
  `download_param` varchar(255) DEFAULT NULL COMMENT 'plugin download param',
  `gmt_created` TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'plugin upload time',
  `gmt_modified` TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
  `installed` int DEFAULT NULL COMMENT 'plugin already installed count',
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- dbgpt.evaluate_manage definition
CREATE TABLE `evaluate_manage` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `evaluate_code` varchar(256) NOT NULL COMMENT 'evaluate unique code',
  `scene_key` varchar(100)  DEFAULT NULL COMMENT 'scene key',
  `scene_value` varchar(256) DEFAULT NULL COMMENT 'scene value',
  `context` text DEFAULT NULL COMMENT 'context',
  `evaluate_metrics` varchar(599) DEFAULT NULL COMMENT 'evaluate metrics',
  `datasets_name` varchar(256) DEFAULT NULL COMMENT 'datasets name',
  `datasets` text DEFAULT NULL COMMENT 'datasets content',
  `storage_type` varchar(256) DEFAULT NULL COMMENT 'result storage type',
  `parallel_num` int DEFAULT NULL COMMENT 'execute parallel thread number',
  `state` VARCHAR(100) DEFAULT NULL COMMENT 'execute state',
  `result` text DEFAULT NULL COMMENT 'evaluate result',
  `log_info` text DEFAULT NULL COMMENT 'evaluate error log',
  `average_score` text DEFAULT NULL COMMENT 'metrics average score',
  `user_id` varchar(100) DEFAULT NULL COMMENT 'user id',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'user name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'system code',
  `gmt_create` TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'benchmark create time',
  `gmt_modified` TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'benchmark finish time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_evaluate` (`evaluate_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- dbgpt.benchmark_summary definition
CREATE TABLE `benchmark_summary` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `round_id` int NOT NULL COMMENT 'task round id',
  `output_path` varchar(512)  NULL COMMENT 'output file path',
  `right` int DEFAULT NULL COMMENT 'right number',
  `wrong` int DEFAULT NULL COMMENT 'wrong number',
  `failed` int DEFAULT NULL COMMENT 'failed number',
  `exception` int DEFAULT NULL COMMENT 'exception number',
  `llm_code` varchar(256) DEFAULT NULL COMMENT 'benchmark llm code',
  `evaluate_code` varchar(256) DEFAULT NULL COMMENT 'benchmark evaluate code',
  `gmt_created` TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'benchmark create time',
  `gmt_modified` TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'benchmark finish time',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- share_links, Store conversation share link tokens
CREATE TABLE `share_links` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Primary key',
  `token` varchar(64) NOT NULL COMMENT 'Unique random share token',
  `conv_uid` varchar(255) NOT NULL COMMENT 'The conversation uid being shared',
  `created_by` varchar(255) DEFAULT NULL COMMENT 'User who created the share link',
  `gmt_created` TIMESTAMP DEFAULT CURRENT_TIMESTAMP COMMENT 'Creation time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_share_token` (`token`),
  KEY `ix_share_links_token` (`token`),
  KEY `ix_share_links_conv_uid` (`conv_uid`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Conversation share link table';


-- connector_instance, Persist MCP connector instances (encrypted credentials, transport/extra config, lifecycle status)
CREATE TABLE IF NOT EXISTS `connector_instance` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `connector_id` varchar(64) NOT NULL COMMENT 'Connector UUID',
  `connector_type` varchar(64) NOT NULL COMMENT 'Connector type, e.g. yuque, feishu, custom_mcp',
  `display_name` varchar(256) DEFAULT NULL COMMENT 'Display name',
  `encrypted_credentials` text COMMENT 'Encrypted credentials JSON',
  `encryption_salt` varchar(256) DEFAULT NULL COMMENT 'Encryption salt',
  `status` varchar(32) DEFAULT NULL COMMENT 'Status: active / error / disconnected / needs_reactivation',
  `config_json` text COMMENT 'Extra config JSON (server_uri, transport, description, auth_type, header_name, ...)',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  `gmt_created` DATETIME DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_connector_instance_connector_id` (`connector_id`),
  KEY `ix_connector_instance_user_name` (`user_name`),
  KEY `ix_connector_instance_sys_code` (`sys_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='MCP connector instance table';

-- dbgpt_serve_scheduled_task, Scheduled task definition table (chat replay type)
CREATE TABLE IF NOT EXISTS `dbgpt_serve_scheduled_task` (
  `owner_id` varchar(255) DEFAULT NULL,
  `resource_type` varchar(64) DEFAULT NULL,
  `resource_id` varchar(128) DEFAULT NULL,
  `lease_owner` varchar(64) DEFAULT NULL,
  `lease_expires_at` datetime DEFAULT NULL,
  KEY `ix_dbgpt_serve_scheduled_task_owner_id` (`owner_id`),
  KEY `ix_dbgpt_serve_scheduled_task_resource_type` (`resource_type`),
  KEY `ix_dbgpt_serve_scheduled_task_resource_id` (`resource_id`),
  KEY `ix_dbgpt_serve_scheduled_task_lease_expires_at` (`lease_expires_at`),
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `task_id` varchar(64) NOT NULL COMMENT 'Task UUID',
  `task_name` varchar(256) NOT NULL COMMENT 'Task name',
  `description` text DEFAULT NULL COMMENT 'Task description',
  `task_type` varchar(32) NOT NULL DEFAULT 'chat_replay' COMMENT 'Task type, e.g. chat_replay',
  `cron_expression` varchar(128) NOT NULL COMMENT 'Cron expression for scheduling',
  `payload_json` text NOT NULL COMMENT 'Frozen conversation snapshot JSON',
  `enabled` tinyint(1) NOT NULL DEFAULT 1 COMMENT 'Whether the task is enabled, 1: enabled, 0: disabled',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  `user_name` varchar(128) DEFAULT NULL COMMENT 'User name',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'System code',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_scheduled_task_task_id` (`task_id`),
  KEY `ix_scheduled_task_task_type` (`task_type`),
  KEY `ix_scheduled_task_user_name` (`user_name`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Scheduled task definition table';

-- dbgpt_serve_scheduled_run, Scheduled task execution history (run records for each task trigger)
CREATE TABLE IF NOT EXISTS `dbgpt_serve_scheduled_run` (
  `output_resource_id` varchar(255) DEFAULT NULL,
  `attempt_count` int NOT NULL DEFAULT 1,
  `result_json` longtext DEFAULT NULL,
  `idempotency_key` varchar(128) DEFAULT NULL,
  UNIQUE KEY `uk_scheduled_run_idempotency` (`task_id`, `idempotency_key`),
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `run_id` varchar(64) NOT NULL COMMENT 'Run UUID',
  `task_id` varchar(64) NOT NULL COMMENT 'Associated task UUID',
  `started_at` datetime NOT NULL COMMENT 'Run start time',
  `finished_at` datetime DEFAULT NULL COMMENT 'Run finish time',
  `status` varchar(32) NOT NULL COMMENT 'Run status: running / success / failed / timeout',
  `result_summary` text DEFAULT NULL COMMENT 'Result summary',
  `error_message` text DEFAULT NULL COMMENT 'Error message if failed',
  `output_conv_uid` varchar(64) DEFAULT NULL COMMENT 'Output conversation UID generated by this run',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_scheduled_run_run_id` (`run_id`),
  KEY `ix_scheduled_run_task_id` (`task_id`),
  KEY `ix_scheduled_run_started_at` (`started_at`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Scheduled task execution history table';

-- dbgpt_session_file, Private persistence for owner-bound session and task files
CREATE TABLE IF NOT EXISTS `dbgpt_session_file` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `file_id` varchar(64) NOT NULL COMMENT 'Public file ID',
  `owner_id` varchar(255) NOT NULL COMMENT 'Owning user ID',
  `session_id` varchar(255) DEFAULT NULL COMMENT 'Interactive session ID',
  `task_id` varchar(64) DEFAULT NULL COMMENT 'Scheduled task ID',
  `display_name` varchar(256) NOT NULL COMMENT 'Display file name',
  `storage_uri` varchar(512) NOT NULL COMMENT 'Private managed storage URI',
  `media_type` varchar(255) NOT NULL COMMENT 'Detected media type',
  `file_kind` varchar(32) NOT NULL COMMENT 'File kind',
  `size_bytes` bigint NOT NULL COMMENT 'File size in bytes',
  `sha256` varchar(64) NOT NULL COMMENT 'File content SHA-256',
  `ordinal` int NOT NULL COMMENT 'Stable order within the scope',
  `status` varchar(32) NOT NULL COMMENT 'File lifecycle status',
  `inspection_json` longtext DEFAULT NULL COMMENT 'Private inspection metadata JSON',
  `error_code` varchar(64) DEFAULT NULL COMMENT 'Private processing error code',
  `error_message` text DEFAULT NULL COMMENT 'Private processing error message',
  `source_file_id` varchar(64) DEFAULT NULL COMMENT 'Source file ID for task lineage',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  CONSTRAINT `ck_session_file_scope` CHECK ((`session_id` IS NULL) <> (`task_id` IS NULL)),
  UNIQUE KEY `uk_session_file_file_id` (`file_id`),
  KEY `idx_session_file_owner_session` (`owner_id`,`session_id`,`ordinal`),
  KEY `idx_session_file_owner_task` (`owner_id`,`task_id`,`ordinal`),
  KEY `idx_session_file_sha256` (`owner_id`,`sha256`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Session file metadata table';

-- v0.8.3: Report/evidence persistence (execution lineage, not model reasoning)
CREATE TABLE IF NOT EXISTS `dbgpt_report` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `report_id` varchar(64) NOT NULL COMMENT 'Stable report identifier',
  `owner_id` varchar(255) NOT NULL COMMENT 'Owning user ID',
  `title` varchar(512) NOT NULL COMMENT 'Latest report title',
  `conv_uid` varchar(255) NOT NULL COMMENT 'Source conversation ID',
  `latest_run_id` varchar(64) NOT NULL COMMENT 'Latest immutable run ID',
  `latest_revision` int NOT NULL COMMENT 'Latest report revision',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `updated_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_report_owner_report` (`owner_id`,`report_id`),
  KEY `idx_report_owner_updated` (`owner_id`,`updated_at`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Owner-scoped report identity';

CREATE TABLE IF NOT EXISTS `dbgpt_report_run` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `run_id` varchar(64) NOT NULL COMMENT 'Immutable report run ID',
  `report_id` varchar(64) NOT NULL COMMENT 'Stable report identifier',
  `owner_id` varchar(255) NOT NULL COMMENT 'Owning user ID',
  `revision` int NOT NULL COMMENT 'Monotonic report revision',
  `schema_version` int NOT NULL COMMENT 'Report protocol schema version',
  `trigger_type` varchar(32) NOT NULL DEFAULT 'interactive' COMMENT 'Run trigger type',
  `parent_run_id` varchar(64) DEFAULT NULL COMMENT 'Parent run for refresh or replay',
  `status` varchar(32) NOT NULL DEFAULT 'completed' COMMENT 'Persisted run status',
  `document_json` longtext NOT NULL COMMENT 'Lossless ReportDocument JSON',
  `created_at` datetime NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT 'Run creation time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_report_run_id` (`run_id`),
  UNIQUE KEY `uk_report_run_owner_report_revision` (`owner_id`,`report_id`,`revision`),
  KEY `idx_report_run_owner_report_created` (`owner_id`,`report_id`,`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Immutable report snapshots';

CREATE TABLE IF NOT EXISTS `dbgpt_report_artifact` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `run_id` varchar(64) NOT NULL COMMENT 'Immutable report run ID',
  `artifact_id` varchar(128) NOT NULL COMMENT 'Artifact ID within the run',
  `artifact_type` varchar(32) NOT NULL COMMENT 'Protocol artifact discriminator',
  `conv_uid` varchar(255) NOT NULL COMMENT 'Producing conversation ID',
  `step_id` varchar(255) NOT NULL COMMENT 'Producing execution step ID',
  `message_id` varchar(255) DEFAULT NULL COMMENT 'Producing message ID',
  `task_id` varchar(64) DEFAULT NULL COMMENT 'Producing scheduled task ID',
  `execution_run_id` varchar(64) DEFAULT NULL COMMENT 'Producing execution run ID',
  `artifact_json` longtext NOT NULL COMMENT 'Lossless artifact JSON',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_report_artifact_run_artifact` (`run_id`,`artifact_id`),
  KEY `idx_report_artifact_execution` (`conv_uid`,`step_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Report artifact query index';

CREATE TABLE IF NOT EXISTS `dbgpt_report_artifact_dependency` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `run_id` varchar(64) NOT NULL COMMENT 'Immutable report run ID',
  `artifact_id` varchar(128) NOT NULL COMMENT 'Dependent artifact ID',
  `input_artifact_id` varchar(128) NOT NULL COMMENT 'Input artifact ID',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_report_artifact_dependency` (`run_id`,`artifact_id`,`input_artifact_id`),
  KEY `idx_report_artifact_dependency_input` (`run_id`,`input_artifact_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Artifact execution lineage edges';

CREATE TABLE IF NOT EXISTS `dbgpt_report_evidence` (
  `id` bigint NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `run_id` varchar(64) NOT NULL COMMENT 'Immutable report run ID',
  `section_id` varchar(128) NOT NULL COMMENT 'Report section ID',
  `block_id` varchar(128) NOT NULL COMMENT 'Report block ID',
  `ordinal` int NOT NULL COMMENT 'Evidence order within the block',
  `artifact_id` varchar(128) NOT NULL COMMENT 'Referenced artifact ID',
  `role` varchar(32) NOT NULL COMMENT 'Evidence role',
  `selector_json` longtext NOT NULL COMMENT 'Artifact source selector JSON',
  `target_selector_json` longtext NOT NULL COMMENT 'Report target selector JSON',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_report_evidence_ordinal` (`run_id`,`block_id`,`ordinal`),
  KEY `idx_report_evidence_artifact` (`run_id`,`artifact_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Report block evidence bindings';

-- code_graph_vertex, AST-extracted code nodes (classes, functions, modules, etc.)
CREATE TABLE IF NOT EXISTS `code_graph_vertex` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `knowledge_id` varchar(100) NOT NULL COMMENT 'Knowledge space ID',
  `vid` varchar(500) NOT NULL COMMENT 'Vertex unique ID within the knowledge space',
  `name` varchar(500) NOT NULL COMMENT 'Node name',
  `node_type` varchar(50) NOT NULL DEFAULT '' COMMENT 'Node type (class, function, module, etc.)',
  `source_file` varchar(500) DEFAULT '' COMMENT 'Source file path',
  `language` varchar(30) DEFAULT '' COMMENT 'Programming language',
  `community` varchar(50) DEFAULT '' COMMENT 'Community ID',
  `props` text DEFAULT NULL COMMENT 'Additional properties JSON',
  `gmt_create` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_cgv_knowledge_vid` (`knowledge_id`,`vid`),
  KEY `idx_cgv_knowledge_id` (`knowledge_id`),
  KEY `idx_cgv_name` (`name`),
  KEY `idx_cgv_node_type` (`node_type`),
  KEY `idx_cgv_source_file` (`source_file`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Code graph vertex table';

-- code_graph_edge, structural relationships (contains, calls, imports, etc.)
CREATE TABLE IF NOT EXISTS `code_graph_edge` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `knowledge_id` varchar(100) NOT NULL COMMENT 'Knowledge space ID',
  `sid` varchar(500) NOT NULL COMMENT 'Source vertex ID',
  `tid` varchar(500) NOT NULL COMMENT 'Target vertex ID',
  `edge_type` varchar(50) NOT NULL DEFAULT 'references' COMMENT 'Edge type (contains, calls, imports, etc.)',
  `confidence` varchar(20) DEFAULT 'EXTRACTED' COMMENT 'Edge confidence',
  `source_file` varchar(500) DEFAULT '' COMMENT 'Source file path',
  `source_location` varchar(30) DEFAULT '' COMMENT 'Source location in file',
  `props` text DEFAULT NULL COMMENT 'Additional properties JSON',
  `gmt_create` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_cge_edge` (`knowledge_id`,`sid`(255),`tid`(255),`edge_type`),
  KEY `idx_cge_knowledge_id` (`knowledge_id`),
  KEY `idx_cge_sid` (`sid`),
  KEY `idx_cge_tid` (`tid`),
  KEY `idx_cge_edge_type` (`edge_type`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Code graph edge table';

-- code_graph_meta, per-knowledge-space graph metadata (counts, build info)
CREATE TABLE IF NOT EXISTS `code_graph_meta` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `knowledge_id` varchar(100) NOT NULL COMMENT 'Knowledge space ID',
  `vertex_count` int DEFAULT 0 COMMENT 'Vertex count',
  `edge_count` int DEFAULT 0 COMMENT 'Edge count',
  `community_count` int DEFAULT 0 COMMENT 'Community count',
  `build_source` varchar(20) DEFAULT '' COMMENT 'Build source type',
  `repo_url` varchar(500) DEFAULT '' COMMENT 'Source repository URL',
  `branch` varchar(100) DEFAULT '' COMMENT 'Source repository branch',
  `build_status` varchar(20) DEFAULT 'completed' COMMENT 'Build status',
  `graph_version` int DEFAULT 1 COMMENT 'Graph version',
  `gmt_create` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_cgm_knowledge_id` (`knowledge_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Code graph metadata table';

-- Dashboard workspace, publishing and collaboration
CREATE TABLE IF NOT EXISTS dbgpt_dashboard (
	id VARCHAR(64) NOT NULL,
	owner_id VARCHAR(255) NOT NULL,
	conversation_id VARCHAR(255),
	source_turn_id VARCHAR(64),
	origin VARCHAR(32) NOT NULL,
	asset_state VARCHAR(32) NOT NULL,
	saved_at DATETIME,
	title VARCHAR(255) NOT NULL,
	description TEXT,
	data_source_id VARCHAR(255) NOT NULL,
	schema_json LONGTEXT NOT NULL,
	current_revision INTEGER NOT NULL,
	status VARCHAR(32) NOT NULL,
	public_slug VARCHAR(64),
	gmt_created DATETIME NOT NULL,
	gmt_modified DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY `ix_dbgpt_dashboard_asset_state` (`asset_state`),
	KEY `ix_dbgpt_dashboard_conversation_id` (`conversation_id`),
	KEY `ix_dbgpt_dashboard_origin` (`origin`),
	KEY `ix_dbgpt_dashboard_owner_id` (`owner_id`),
	UNIQUE KEY `ix_dbgpt_dashboard_public_slug` (`public_slug`),
	KEY `ix_dbgpt_dashboard_saved_at` (`saved_at`),
	KEY `ix_dbgpt_dashboard_source_turn_id` (`source_turn_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_annotation (
	id VARCHAR(64) NOT NULL,
	dashboard_id VARCHAR(64) NOT NULL,
	actor_id VARCHAR(255) NOT NULL,
	conversation_id VARCHAR(255),
	source_turn_id VARCHAR(64),
	base_revision INTEGER NOT NULL,
	target_json LONGTEXT NOT NULL,
	prompt LONGTEXT NOT NULL,
	intent VARCHAR(32) NOT NULL DEFAULT 'modify',
	status VARCHAR(32) NOT NULL,
	proposal_json LONGTEXT,
	resolved_at DATETIME,
	gmt_created DATETIME NOT NULL,
	gmt_modified DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY `ix_dbgpt_dashboard_annotation_actor_id` (`actor_id`),
	KEY `ix_dbgpt_dashboard_annotation_base_revision` (`base_revision`),
	KEY `ix_dbgpt_dashboard_annotation_conversation_id` (`conversation_id`),
	KEY `ix_dbgpt_dashboard_annotation_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_annotation_gmt_created` (`gmt_created`),
	KEY `ix_dbgpt_dashboard_annotation_resolved_at` (`resolved_at`),
	KEY `ix_dbgpt_dashboard_annotation_source_turn_id` (`source_turn_id`),
	KEY `ix_dbgpt_dashboard_annotation_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_audit (
	id BIGINT NOT NULL AUTO_INCREMENT,
	dashboard_id VARCHAR(64) NOT NULL,
	actor_id VARCHAR(255) NOT NULL,
	action VARCHAR(64) NOT NULL,
	target_type VARCHAR(64) NOT NULL,
	target_id VARCHAR(255),
	details_json LONGTEXT NOT NULL,
	request_id VARCHAR(64),
	gmt_created DATETIME NOT NULL,
	PRIMARY KEY (id),
	KEY `ix_dbgpt_dashboard_audit_action` (`action`),
	KEY `ix_dbgpt_dashboard_audit_actor_id` (`actor_id`),
	KEY `ix_dbgpt_dashboard_audit_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_audit_gmt_created` (`gmt_created`),
	KEY `ix_dbgpt_dashboard_audit_request_id` (`request_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_cover (
	owner_id VARCHAR(255) NOT NULL,
	dashboard_id VARCHAR(64) NOT NULL,
	revision INTEGER NOT NULL,
	image LONGTEXT NOT NULL,
	captured_at DATETIME NOT NULL,
	PRIMARY KEY (owner_id, dashboard_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_edit_version (
	id BIGINT NOT NULL AUTO_INCREMENT,
	dashboard_id VARCHAR(64) NOT NULL,
	revision INTEGER NOT NULL,
	schema_json LONGTEXT NOT NULL,
	source VARCHAR(64) NOT NULL,
	actor_id VARCHAR(255) NOT NULL,
	operation_id VARCHAR(64),
	gmt_created DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uk_dashboard_edit_version UNIQUE (dashboard_id, revision),
	KEY `ix_dbgpt_dashboard_edit_version_actor_id` (`actor_id`),
	KEY `ix_dbgpt_dashboard_edit_version_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_edit_version_gmt_created` (`gmt_created`),
	KEY `ix_dbgpt_dashboard_edit_version_operation_id` (`operation_id`),
	KEY `ix_dbgpt_dashboard_edit_version_source` (`source`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_folder (
	id VARCHAR(64) NOT NULL,
	owner_id VARCHAR(255) NOT NULL,
	name VARCHAR(80) NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uk_dashboard_folder_name UNIQUE (owner_id, name),
	KEY `ix_dbgpt_dashboard_folder_owner_id` (`owner_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_folder_item (
	owner_id VARCHAR(255) NOT NULL,
	dashboard_id VARCHAR(64) NOT NULL,
	folder_id VARCHAR(64) NOT NULL,
	PRIMARY KEY (owner_id, dashboard_id),
	KEY `ix_dbgpt_dashboard_folder_item_folder_id` (`folder_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_live_share (
	dashboard_id VARCHAR(64) NOT NULL,
	token_hash VARCHAR(64) NOT NULL,
	owner_id VARCHAR(255) NOT NULL,
	revision INTEGER NOT NULL,
	schema_json LONGTEXT NOT NULL,
	cache_json LONGTEXT NOT NULL,
	gmt_created DATETIME NOT NULL,
	last_attempt_at DATETIME NOT NULL,
	expires_at DATETIME NOT NULL,
	revoked_at DATETIME,
	PRIMARY KEY (dashboard_id),
	UNIQUE (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_member (
	id INTEGER NOT NULL AUTO_INCREMENT,
	dashboard_id VARCHAR(64) NOT NULL,
	principal_id VARCHAR(255) NOT NULL,
	`role` VARCHAR(32) NOT NULL,
	created_by VARCHAR(255) NOT NULL,
	gmt_created DATETIME NOT NULL,
	gmt_modified DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uk_dashboard_member_principal UNIQUE (dashboard_id, principal_id),
	KEY `ix_dbgpt_dashboard_member_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_member_principal_id` (`principal_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_operation (
	id BIGINT NOT NULL AUTO_INCREMENT,
	dashboard_id VARCHAR(64) NOT NULL,
	operation_id VARCHAR(64) NOT NULL,
	client_id VARCHAR(128) NOT NULL,
	actor_id VARCHAR(255) NOT NULL,
	base_revision INTEGER NOT NULL,
	applied_revision INTEGER NOT NULL,
	patch_json LONGTEXT NOT NULL,
	gmt_created DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uk_dashboard_operation_id UNIQUE (dashboard_id, operation_id),
	CONSTRAINT uk_dashboard_operation_revision UNIQUE (dashboard_id, applied_revision),
	KEY `ix_dbgpt_dashboard_operation_actor_id` (`actor_id`),
	KEY `ix_dbgpt_dashboard_operation_client_id` (`client_id`),
	KEY `ix_dbgpt_dashboard_operation_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_operation_gmt_created` (`gmt_created`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_revision (
	id INTEGER NOT NULL AUTO_INCREMENT,
	dashboard_id VARCHAR(64) NOT NULL,
	revision INTEGER NOT NULL,
	schema_json LONGTEXT NOT NULL,
	snapshot_json LONGTEXT NOT NULL,
	validation_json LONGTEXT NOT NULL,
	share_token_hash VARCHAR(64) NOT NULL,
	gmt_published DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uk_dashboard_published_revision UNIQUE (dashboard_id, revision),
	CONSTRAINT uk_dashboard_share_token_hash UNIQUE (share_token_hash),
	KEY `ix_dbgpt_dashboard_revision_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_revision_share_token_hash` (`share_token_hash`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_share (
	id INTEGER NOT NULL AUTO_INCREMENT,
	dashboard_id VARCHAR(64) NOT NULL,
	revision INTEGER NOT NULL,
	token_hash VARCHAR(64) NOT NULL,
	created_by VARCHAR(255) NOT NULL,
	expires_at DATETIME,
	revoked_at DATETIME,
	gmt_created DATETIME NOT NULL,
	PRIMARY KEY (id),
	CONSTRAINT uk_dashboard_share_token UNIQUE (token_hash),
	KEY `ix_dbgpt_dashboard_share_created_by` (`created_by`),
	KEY `ix_dbgpt_dashboard_share_dashboard_id` (`dashboard_id`),
	KEY `ix_dbgpt_dashboard_share_expires_at` (`expires_at`),
	KEY `ix_dbgpt_dashboard_share_revision` (`revision`),
	KEY `ix_dbgpt_dashboard_share_revoked_at` (`revoked_at`),
	KEY `ix_dbgpt_dashboard_share_token_hash` (`token_hash`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_dashboard_share_secret (
	token_hash VARCHAR(64) NOT NULL,
	ciphertext VARCHAR(512) NOT NULL,
	PRIMARY KEY (token_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS dbgpt_uploaded_dataset (
	dataset_id VARCHAR(64) NOT NULL,
	owner_id VARCHAR(255) NOT NULL,
	conversation_id VARCHAR(255) NOT NULL,
	database_name VARCHAR(255) NOT NULL,
	database_path TEXT NOT NULL,
	batch_dir TEXT NOT NULL,
	manifest_json LONGTEXT NOT NULL,
	relationships_json LONGTEXT NOT NULL,
	status VARCHAR(32) NOT NULL,
	error_message TEXT,
	gmt_created DATETIME NOT NULL,
	gmt_modified DATETIME NOT NULL,
	PRIMARY KEY (dataset_id),
	KEY `ix_dbgpt_uploaded_dataset_conversation_id` (`conversation_id`),
	UNIQUE KEY `ix_dbgpt_uploaded_dataset_database_name` (`database_name`),
	KEY `ix_dbgpt_uploaded_dataset_owner_id` (`owner_id`),
	KEY `ix_dbgpt_uploaded_dataset_status` (`status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- v0.8.3: LLM wiki index for knowledge spaces
CREATE TABLE IF NOT EXISTS `knowledge_wiki_page` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `space_id` int DEFAULT NULL COMMENT 'Knowledge space id',
  `slug` varchar(255) CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL COMMENT 'Page slug within the space',
  `title` varchar(255) DEFAULT NULL COMMENT 'Page title',
  `page_type` varchar(32) DEFAULT NULL COMMENT 'summary, entity, concept, index, synthesis or comparison',
  `status` varchar(32) DEFAULT 'published' COMMENT 'Page status',
  `content` longtext DEFAULT NULL COMMENT 'Page content',
  `summary` text DEFAULT NULL COMMENT 'Page summary',
  `aliases` text DEFAULT NULL COMMENT 'JSON list of aliases',
  `parent_slug` varchar(255) DEFAULT NULL COMMENT 'Parent page slug',
  `category_path` text DEFAULT NULL COMMENT 'JSON list of category path segments',
  `depth` int DEFAULT 0 COMMENT 'Depth in the category tree',
  `sort_order` int DEFAULT 0 COMMENT 'Sort order among siblings',
  `source_refs` text DEFAULT NULL COMMENT 'JSON list of source documents',
  `chunk_refs` text DEFAULT NULL COMMENT 'JSON list of source chunk ids',
  `in_links` text DEFAULT NULL COMMENT 'JSON list of linking page slugs',
  `out_links` text DEFAULT NULL COMMENT 'JSON list of linked page slugs',
  `version` int DEFAULT 1 COMMENT 'Page version',
  `last_edit_source` varchar(16) DEFAULT 'pipeline' COMMENT 'pipeline, agent, user or revert',
  `gmt_created` datetime DEFAULT NULL COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT NULL COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  KEY `ix_knowledge_wiki_page_space_id` (`space_id`),
  KEY `ix_knowledge_wiki_page_slug` (`slug`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Knowledge wiki page table';

CREATE TABLE IF NOT EXISTS `knowledge_wiki_page_revision` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `page_id` int DEFAULT NULL COMMENT 'Wiki page id',
  `space_id` int DEFAULT NULL COMMENT 'Knowledge space id',
  `version` int DEFAULT NULL COMMENT 'Superseded page version',
  `title` varchar(255) DEFAULT NULL COMMENT 'Page title at this version',
  `content` longtext DEFAULT NULL COMMENT 'Page content at this version',
  `summary` text DEFAULT NULL COMMENT 'Page summary at this version',
  `aliases` text DEFAULT NULL COMMENT 'JSON list of aliases at this version',
  `edit_source` varchar(16) DEFAULT NULL COMMENT 'Edit source of this version',
  `editor` varchar(64) DEFAULT NULL COMMENT 'Editor that superseded this version',
  `gmt_created` datetime DEFAULT NULL COMMENT 'Record creation time',
  PRIMARY KEY (`id`),
  KEY `ix_knowledge_wiki_page_revision_page_id` (`page_id`),
  KEY `ix_knowledge_wiki_page_revision_space_id` (`space_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Knowledge wiki page revision table';

CREATE TABLE IF NOT EXISTS `knowledge_wiki_task` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `space_id` int DEFAULT NULL COMMENT 'Knowledge space id',
  `task_type` varchar(32) DEFAULT NULL COMMENT 'wiki:ingest, wiki:finalize or wiki:reconcile',
  `status` varchar(16) DEFAULT 'pending' COMMENT 'pending, running, done, failed or dead',
  `payload` text DEFAULT NULL COMMENT 'Task payload JSON',
  `run_after` datetime DEFAULT NULL COMMENT 'Earliest time the task may run',
  `retry_count` int DEFAULT 0 COMMENT 'Number of failed attempts',
  `last_error` text DEFAULT NULL COMMENT 'Last error message',
  `gmt_created` datetime DEFAULT NULL COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT NULL COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  KEY `ix_knowledge_wiki_task_space_id` (`space_id`),
  KEY `ix_knowledge_wiki_task_task_type` (`task_type`),
  KEY `ix_knowledge_wiki_task_status_run_after` (`status`,`run_after`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Knowledge wiki task queue table';

-- v0.8.3: Knowledge source connectors that sync external content into a space
CREATE TABLE IF NOT EXISTS `knowledge_source` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `space_id` int DEFAULT NULL COMMENT 'Knowledge space id',
  `name` varchar(128) DEFAULT NULL COMMENT 'Source name',
  `type` varchar(64) DEFAULT NULL COMMENT 'Connector type',
  `config` text DEFAULT NULL COMMENT 'Encrypted connector config',
  `target_resource_ids` text DEFAULT NULL COMMENT 'JSON list of external resource ids',
  `mapping_json` longtext DEFAULT NULL COMMENT 'JSON map of external id to document id',
  `interval_minutes` int DEFAULT 0 COMMENT 'Sync interval in minutes, 0 means manual only',
  `sync_mode` varchar(16) DEFAULT 'incremental' COMMENT 'incremental or full',
  `conflict_strategy` varchar(16) DEFAULT 'overwrite' COMMENT 'Conflict strategy',
  `sync_deletions` int DEFAULT 0 COMMENT 'Whether deletions are synced, 1: yes, 0: no',
  `status` varchar(16) DEFAULT 'active' COMMENT 'active, paused, running or error',
  `last_sync_at` datetime DEFAULT NULL COMMENT 'Last sync time',
  `last_sync_cursor` longtext DEFAULT NULL COMMENT 'Last sync cursor JSON',
  `last_sync_result` text DEFAULT NULL COMMENT 'Last sync result JSON',
  `error_message` text DEFAULT NULL COMMENT 'Last error message',
  `gmt_created` datetime DEFAULT NULL COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT NULL COMMENT 'Record update time',
  PRIMARY KEY (`id`),
  KEY `ix_knowledge_source_space_id` (`space_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Knowledge source binding table';

CREATE TABLE IF NOT EXISTS `knowledge_source_keystore` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `key_text` text DEFAULT NULL COMMENT 'Key used to encrypt knowledge source configs',
  `gmt_created` datetime DEFAULT NULL COMMENT 'Record creation time',
  `gmt_modified` datetime DEFAULT NULL COMMENT 'Record update time',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Knowledge source key store table';

CREATE TABLE IF NOT EXISTS `knowledge_source_sync_log` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'Auto increment id',
  `source_id` int DEFAULT NULL COMMENT 'Knowledge source id',
  `space_id` int DEFAULT NULL COMMENT 'Knowledge space id',
  `trigger` varchar(16) DEFAULT NULL COMMENT 'manual or scheduler',
  `mode` varchar(16) DEFAULT NULL COMMENT 'incremental or full',
  `items_created` int DEFAULT 0 COMMENT 'Number of created items',
  `items_updated` int DEFAULT 0 COMMENT 'Number of updated items',
  `items_skipped` int DEFAULT 0 COMMENT 'Number of skipped items',
  `items_failed` int DEFAULT 0 COMMENT 'Number of failed items',
  `status` varchar(16) DEFAULT NULL COMMENT 'success or failed',
  `error` text DEFAULT NULL COMMENT 'Error message',
  `started_at` datetime DEFAULT NULL COMMENT 'Sync start time',
  `finished_at` datetime DEFAULT NULL COMMENT 'Sync finish time',
  PRIMARY KEY (`id`),
  KEY `ix_knowledge_source_sync_log_source_id` (`source_id`),
  KEY `ix_knowledge_source_sync_log_space_id` (`space_id`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Knowledge source sync log table';

-- dbgpt_serve_plugins, expert-suite (scenario suite) install/enable registry.
-- Content lives in the suite package on disk; this table records install state,
-- version pin source and a rebuildable manifest snapshot (derived projection).
CREATE TABLE IF NOT EXISTS `dbgpt_serve_plugins` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `name` varchar(255) NOT NULL COMMENT 'suite slug, e.g. db-query',
  `display` varchar(255) DEFAULT NULL COMMENT 'display name',
  `icon` varchar(64) DEFAULT NULL COMMENT 'icon emoji',
  `scenario_id` varchar(64) DEFAULT NULL COMMENT 'query|analysis|ops',
  `version` varchar(64) NOT NULL COMMENT 'installed/active version',
  `source` varchar(32) NOT NULL DEFAULT 'official' COMMENT 'official|enterprise|market',
  `execution` varchar(16) DEFAULT 'react' COMMENT 'react|flow',
  `status` varchar(16) NOT NULL DEFAULT 'installed' COMMENT 'installed|enabled|disabled',
  `workspace_id` varchar(128) DEFAULT NULL COMMENT 'instance scope; NULL=global',
  `package_path` varchar(512) DEFAULT NULL COMMENT 'package location (source of truth)',
  `package_digest` varchar(64) DEFAULT NULL COMMENT 'sha256 of package for drift detect',
  `manifest_snapshot` text DEFAULT NULL COMMENT 'derived JSON projection, rebuildable',
  `use_count` int DEFAULT 0 COMMENT 'pin/invoke count',
  `enabled_at` datetime DEFAULT NULL COMMENT 'last enabled time',
  `user_name` varchar(255) DEFAULT NULL COMMENT 'installer/owner',
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'system code',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'install time',
  `gmt_modified` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT 'update time',
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_plugins_ws_name` (`workspace_id`, `name`),
  KEY `idx_plugins_scenario` (`scenario_id`),
  KEY `idx_plugins_status` (`status`),
  KEY `idx_plugins_sys_code` (`sys_code`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Expert suite install/enable registry';

-- dbgpt_serve_plugins_event, suite audit / timeline events.
CREATE TABLE IF NOT EXISTS `dbgpt_serve_plugins_event` (
  `id` int NOT NULL AUTO_INCREMENT COMMENT 'autoincrement id',
  `suite_name` varchar(255) NOT NULL COMMENT 'suite slug',
  `event_type` varchar(32) NOT NULL COMMENT 'install|enable|disable|uninstall|upgrade|switch|pin',
  `from_version` varchar(64) DEFAULT NULL,
  `to_version` varchar(64) DEFAULT NULL,
  `conv_uid` varchar(128) DEFAULT NULL COMMENT 'conversation for switch/pin events',
  `workspace_id` varchar(128) DEFAULT NULL,
  `detail` text DEFAULT NULL COMMENT 'JSON payload',
  `user_name` varchar(255) DEFAULT NULL,
  `sys_code` varchar(128) DEFAULT NULL COMMENT 'system code',
  `gmt_created` datetime DEFAULT CURRENT_TIMESTAMP COMMENT 'event time',
  PRIMARY KEY (`id`),
  KEY `idx_plugins_event_suite` (`suite_name`),
  KEY `idx_plugins_event_type` (`event_type`),
  KEY `idx_plugins_event_conv` (`conv_uid`),
  KEY `idx_plugins_event_created` (`gmt_created`)
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='Expert suite audit/timeline events';

-- Example database for chat users (moved to end to avoid breaking dbgpt database context)
CREATE
DATABASE IF NOT EXISTS EXAMPLE_1;
use EXAMPLE_1;
CREATE TABLE IF NOT EXISTS `users`
(
    `id`       int         NOT NULL AUTO_INCREMENT,
    `username` varchar(50) NOT NULL COMMENT '用户名',
    `password` varchar(50) NOT NULL COMMENT '密码',
    `email`    varchar(50) NOT NULL COMMENT '邮箱',
    `phone`    varchar(20) DEFAULT NULL COMMENT '电话',
    PRIMARY KEY (`id`),
    KEY        `idx_username` (`username`) COMMENT '索引：按用户名查询'
) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4 COMMENT='聊天用户表';

INSERT INTO users (username, password, email, phone)
VALUES ('user_1', 'password_1', 'user_1@example.com', '12345678901');
INSERT INTO users (username, password, email, phone)
VALUES ('user_2', 'password_2', 'user_2@example.com', '12345678902');
INSERT INTO users (username, password, email, phone)
VALUES ('user_3', 'password_3', 'user_3@example.com', '12345678903');
INSERT INTO users (username, password, email, phone)
VALUES ('user_4', 'password_4', 'user_4@example.com', '12345678904');
INSERT INTO users (username, password, email, phone)
VALUES ('user_5', 'password_5', 'user_5@example.com', '12345678905');
INSERT INTO users (username, password, email, phone)
VALUES ('user_6', 'password_6', 'user_6@example.com', '12345678906');
INSERT INTO users (username, password, email, phone)
VALUES ('user_7', 'password_7', 'user_7@example.com', '12345678907');
INSERT INTO users (username, password, email, phone)
VALUES ('user_8', 'password_8', 'user_8@example.com', '12345678908');
INSERT INTO users (username, password, email, phone)
VALUES ('user_9', 'password_9', 'user_9@example.com', '12345678909');
INSERT INTO users (username, password, email, phone)
VALUES ('user_10', 'password_10', 'user_10@example.com', '12345678900');
INSERT INTO users (username, password, email, phone)
VALUES ('user_11', 'password_11', 'user_11@example.com', '12345678901');
INSERT INTO users (username, password, email, phone)
VALUES ('user_12', 'password_12', 'user_12@example.com', '12345678902');
INSERT INTO users (username, password, email, phone)
VALUES ('user_13', 'password_13', 'user_13@example.com', '12345678903');
INSERT INTO users (username, password, email, phone)
VALUES ('user_14', 'password_14', 'user_14@example.com', '12345678904');
INSERT INTO users (username, password, email, phone)
VALUES ('user_15', 'password_15', 'user_15@example.com', '12345678905');
INSERT INTO users (username, password, email, phone)
VALUES ('user_16', 'password_16', 'user_16@example.com', '12345678906');
INSERT INTO users (username, password, email, phone)
VALUES ('user_17', 'password_17', 'user_17@example.com', '12345678907');
INSERT INTO users (username, password, email, phone)
VALUES ('user_18', 'password_18', 'user_18@example.com', '12345678908');
INSERT INTO users (username, password, email, phone)
VALUES ('user_19', 'password_19', 'user_19@example.com', '12345678909');
INSERT INTO users (username, password, email, phone)
VALUES ('user_20', 'password_20', 'user_20@example.com', '12345678900');
