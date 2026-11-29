export type CloudFile = {
  id: number;
  filename: string;
  folder_id: number | null;
  storage?: string;
};

export type FolderInfo = { id: number; name: string; parent_id: number | null };
export type FolderNode = FolderInfo & { children: FolderNode[] };
export type FolderContents = { location: "root" | FolderInfo; folders: FolderInfo[]; files: CloudFile[] };

export type ShareRecord = {
  id: number;
  file_id: number;
  filename: string | null;
  type: "link" | "user";
  recipient_email: string | null;
  created_at: string;
  expires_at: string;
  max_downloads: number;
  download_count: number;
  revoked: boolean;
  active: boolean;
  password_protected: boolean;
};
export type ShareLinkResponse = { share_api_url: string; share_token: string; share: ShareRecord };
export type StorageStats = {
  total_files: number;
  s3_files: number;
  local_files: number;
  total_measured_bytes: number;
  measured_files: number;
  unknown_size_files: number;
  size_scan_limit: number;
};
export type LoginResponse = { access_token: string; token_type: string };
export type PublicShareInfo = { filename?: string; password_required: boolean; downloads_remaining: number; expires_at: string };
