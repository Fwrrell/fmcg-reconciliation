'use client';

import React, { useState, useRef, useCallback, useEffect } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Upload,
  File as FileIcon,
  Check,
  AlertCircle,
  X,
  RotateCcw,
  FileText,
  Image as ImageIcon,
  Film,
  Music,
  Archive,
  Code
} from 'lucide-react';
import { cn } from '../../lib/utils';
import { motionTransitions } from '../../lib/motion-tokens';

export type FileUploadStatus = 'queued' | 'uploading' | 'processing' | 'complete' | 'error';

export interface UploadFileItem {
  id: string;
  name: string;
  size: number;
  type: string;
  progress: number;
  status: FileUploadStatus;
  errorMessage?: string;
  rawFile?: File;
}

export interface AnimatedFileUploadProps {
  /** Allow multiple files selection and upload */
  multiple?: boolean;
  /** Accepted MIME types or extensions (e.g., "image/*,application/pdf" or [".png", ".jpg"]) */
  accept?: string | string[];
  /** Maximum file size in bytes (e.g., 10 * 1024 * 1024 for 10MB) */
  maxSize?: number;
  /** Maximum number of files allowed when multiple is true */
  maxFiles?: number;
  /** Custom label for primary drop title */
  dropTitle?: string;
  /** Custom label for secondary browse action */
  dropSubtitle?: string;
  /** Layout mode: standard full-size or compact inline */
  variant?: 'standard' | 'compact';
  /** Disabled state */
  disabled?: boolean;
  /** Initial files list for controlled or default showcase */
  initialFiles?: UploadFileItem[];
  /** Callback fired when files are dropped or selected */
  onFilesSelected?: (files: File[]) => void;
  /** Callback fired when a file upload completes */
  onUploadComplete?: (file: UploadFileItem) => void;
  /** Callback fired when a file is removed from the list */
  onFileRemove?: (file: UploadFileItem) => void;
  /** Custom upload simulation or upload handler returning a promise */
  uploadHandler?: (
    file: UploadFileItem,
    onProgress: (progress: number) => void
  ) => Promise<void>;
  /** Custom class name */
  className?: string;
}

const formatFileSize = (bytes: number): string => {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return `${parseFloat((bytes / Math.pow(k, i)).toFixed(1))} ${sizes[i]}`;
};

const getFileIcon = (fileName: string, mimeType: string) => {
  const ext = fileName.split('.').pop()?.toLowerCase() || '';
  if (mimeType.startsWith('image/') || ['jpg', 'jpeg', 'png', 'svg', 'webp', 'gif'].includes(ext)) {
    return ImageIcon;
  }
  if (mimeType.startsWith('video/') || ['mp4', 'mov', 'webm', 'mkv'].includes(ext)) {
    return Film;
  }
  if (mimeType.startsWith('audio/') || ['mp3', 'wav', 'ogg', 'flac'].includes(ext)) {
    return Music;
  }
  if (['zip', 'rar', 'tar', 'gz', '7z'].includes(ext)) {
    return Archive;
  }
  if (['ts', 'tsx', 'js', 'jsx', 'json', 'html', 'css', 'py', 'rs', 'go'].includes(ext)) {
    return Code;
  }
  if (['pdf', 'doc', 'docx', 'txt', 'md'].includes(ext)) {
    return FileText;
  }
  return FileIcon;
};

export const AnimatedFileUpload: React.FC<AnimatedFileUploadProps> = ({
  multiple = true,
  accept,
  maxSize = 25 * 1024 * 1024,
  maxFiles = 10,
  dropTitle = 'Drop files here',
  dropSubtitle = 'or browse from your device',
  variant = 'standard',
  disabled = false,
  initialFiles,
  onFilesSelected,
  onUploadComplete,
  onFileRemove,
  uploadHandler,
  className,
}) => {
  const [isDragOver, setIsDragOver] = useState(false);
  const [files, setFiles] = useState<UploadFileItem[]>(initialFiles || []);
  const [limitMessage, setLimitMessage] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const filesRef = useRef<UploadFileItem[]>(files);

  const acceptString = Array.isArray(accept) ? accept.join(',') : accept;

  useEffect(() => {
    filesRef.current = files;
  }, [files]);

  const simulateUpload = useCallback(
    (fileItem: UploadFileItem) => {
      let currentProgress = 0;
      const interval = setInterval(() => {
        currentProgress += Math.floor(Math.random() * 18) + 12;
        if (currentProgress >= 90 && currentProgress < 100) {
          setFiles((prev) =>
            prev.map((f) =>
              f.id === fileItem.id
                ? { ...f, progress: 92, status: 'processing' }
                : f
            )
          );
        } else if (currentProgress >= 100) {
          clearInterval(interval);
          setFiles((prev) =>
            prev.map((f) => {
              if (f.id === fileItem.id) {
                const updated = { ...f, progress: 100, status: 'complete' as const };
                onUploadComplete?.(updated);
                return updated;
              }
              return f;
            })
          );
        } else {
          setFiles((prev) =>
            prev.map((f) =>
              f.id === fileItem.id
                ? { ...f, progress: currentProgress, status: 'uploading' }
                : f
            )
          );
        }
      }, 180);
    },
    [onUploadComplete]
  );

  const processIncomingFiles = useCallback(
    (incoming: File[]) => {
      if (disabled) return;

      const availableSlots = multiple ? Math.max(maxFiles - filesRef.current.length, 0) : 1;
      const accepted = incoming.slice(0, availableSlots);
      const overflowCount = incoming.length - accepted.length;

      setLimitMessage(
        overflowCount > 0
          ? `Maksimal ${maxFiles} file per unggahan. ${overflowCount} file tidak ditambahkan.`
          : null
      );

      if (accepted.length === 0) return;

      const validFiles: UploadFileItem[] = [];

      accepted.forEach((file) => {
        const id = `${file.name}-${Date.now()}-${Math.random().toString(36).substring(2, 7)}`;
        const isOverSize = maxSize && file.size > maxSize;

        if (isOverSize) {
          validFiles.push({
            id,
            name: file.name,
            size: file.size,
            type: file.type,
            progress: 0,
            status: 'error',
            errorMessage: `Ukuran file melebihi batas (${formatFileSize(maxSize)}).`,
            rawFile: file,
          });
        } else {
          validFiles.push({
            id,
            name: file.name,
            size: file.size,
            type: file.type,
            progress: 0,
            status: 'uploading',
            rawFile: file,
          });
        }
      });

      setFiles((prev) => {
        const combined = multiple ? [...validFiles, ...prev] : validFiles;
        filesRef.current = combined.slice(0, maxFiles);
        return filesRef.current;
      });

      onFilesSelected?.(accepted);

      validFiles.forEach((fileItem) => {
        if (fileItem.status === 'error') return;

        if (uploadHandler) {
          uploadHandler(fileItem, (progress) => {
            setFiles((prev) =>
              prev.map((f) =>
                f.id === fileItem.id ? { ...f, progress } : f
              )
            );
          })
            .then(() => {
              setFiles((prev) =>
                prev.map((f) =>
                  f.id === fileItem.id
                    ? { ...f, progress: 100, status: 'complete' }
                    : f
                )
              );
              onUploadComplete?.(fileItem);
            })
            .catch((err) => {
              setFiles((prev) =>
                prev.map((f) =>
                  f.id === fileItem.id
                    ? {
                        ...f,
                        status: 'error',
                        errorMessage: err?.message || 'Unggah gagal',
                      }
                    : f
                )
              );
            });
        } else {
          simulateUpload(fileItem);
        }
      });
    },
    [disabled, maxSize, multiple, maxFiles, onFilesSelected, onUploadComplete, uploadHandler, simulateUpload]
  );

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (!disabled && !isDragOver) {
      setIsDragOver(true);
    }
  };

  const handleDragLeave = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setIsDragOver(false);
    if (disabled) return;

    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const droppedFiles = Array.from(e.dataTransfer.files);
      processIncomingFiles(multiple ? droppedFiles : [droppedFiles[0]]);
    }
  };

  const handleFileInputChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files.length > 0) {
      const selected = Array.from(e.target.files);
      processIncomingFiles(multiple ? selected : [selected[0]]);
      if (inputRef.current) {
        inputRef.current.value = '';
      }
    }
  };

  const handleRemoveFile = (file: UploadFileItem) => {
    onFileRemove?.(file);
    setFiles((prev) => {
      const next = prev.filter((f) => f.id !== file.id);
      filesRef.current = next;
      return next;
    });
  };

  const handleRetryFile = (fileItem: UploadFileItem) => {
    setFiles((prev) =>
      prev.map((f) =>
        f.id === fileItem.id
          ? { ...f, progress: 0, status: 'uploading', errorMessage: undefined }
          : f
      )
    );

    if (uploadHandler) {
      uploadHandler(fileItem, (progress) => {
        setFiles((prev) =>
          prev.map((f) => (f.id === fileItem.id ? { ...f, progress } : f))
        );
      })
        .then(() => {
          setFiles((prev) =>
            prev.map((f) =>
              f.id === fileItem.id
                ? { ...f, progress: 100, status: 'complete' }
                : f
            )
          );
          onUploadComplete?.(fileItem);
        })
        .catch((err) => {
          setFiles((prev) =>
            prev.map((f) =>
              f.id === fileItem.id
                ? { ...f, status: 'error', errorMessage: err?.message || 'Unggah gagal' }
                : f
            )
          );
        });
    } else {
      simulateUpload(fileItem);
    }
  };

  const isCompact = variant === 'compact';

  return (
    <div className={cn('w-full select-none font-sans', className)}>
      <input
        ref={inputRef}
        type="file"
        multiple={multiple}
        accept={acceptString}
        onChange={handleFileInputChange}
        disabled={disabled}
        className="hidden"
        aria-label="Unggah file"
      />

      <motion.div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => !disabled && inputRef.current?.click()}
        onKeyDown={(e) => {
          if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
            e.preventDefault();
            inputRef.current?.click();
          }
        }}
        tabIndex={disabled ? -1 : 0}
        role="button"
        aria-disabled={disabled}
        whileHover={disabled ? undefined : { scale: 1.005 }}
        animate={{ scale: isDragOver ? 1.01 : 1 }}
        transition={motionTransitions.springSnappy}
        className={cn(
          'relative flex flex-col items-center justify-center text-center cursor-pointer border border-dashed rounded-2xl transition-colors focus-ring',
          isCompact ? 'p-5 min-h-[120px]' : 'p-8 sm:p-10 min-h-[180px]',
          isDragOver
            ? 'border-slate-400 bg-slate-100'
            : 'border-slate-300 bg-slate-50 hover:border-slate-400 hover:bg-slate-100',
          disabled && 'opacity-40 cursor-not-allowed border-solid'
        )}
      >
        <motion.div
          animate={{
            y: isDragOver ? -3 : 0,
            scale: isDragOver ? 1.08 : 1,
          }}
          transition={motionTransitions.springSnappy}
          className="w-10 h-10 rounded-xl bg-white border border-slate-200 flex items-center justify-center text-slate-400 mb-3"
        >
          <Upload className={cn('w-5 h-5 transition-colors', isDragOver ? 'text-slate-900' : 'text-slate-400')} />
        </motion.div>

        <div className="space-y-1">
          <p className="text-sm font-medium text-slate-700">{dropTitle}</p>
          <p className="text-xs text-slate-500">
            {dropSubtitle}{' '}
            {maxSize && (
              <span className="text-slate-400">
                (maks. {formatFileSize(maxSize)})
              </span>
            )}
          </p>
        </div>
      </motion.div>

      {limitMessage && (
        <p className="mt-2 flex items-center gap-1.5 text-xs text-amber-700">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" />
          {limitMessage}
        </p>
      )}

      <AnimatePresence mode="popLayout">
        {files.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            transition={motionTransitions.springGentle}
            className="mt-4 space-y-2"
          >
            <div className="flex items-center justify-between px-1 text-[11px] font-mono text-slate-400 uppercase tracking-wider">
              <span>File ({files.length})</span>
            </div>

            <div className="max-h-64 space-y-2 overflow-y-auto pr-1">
              {files.map((file) => {
                const IconComponent = getFileIcon(file.name, file.type);
                const isComplete = file.status === 'complete';
                const isError = file.status === 'error';
                const isProcessing = file.status === 'processing';
                const isUploading = file.status === 'uploading';

                return (
                  <motion.div
                    key={file.id}
                    layout
                    initial={{ opacity: 0, y: 10, scale: 0.98 }}
                    animate={{ opacity: 1, y: 0, scale: 1 }}
                    exit={{ opacity: 0, scale: 0.95, transition: { duration: 0.15 } }}
                    transition={motionTransitions.springGentle}
                    className={cn(
                      'relative overflow-hidden rounded-xl border p-3 sm:p-3.5 bg-white transition-colors',
                      isError
                        ? 'border-rose-200 bg-rose-50/40'
                        : isComplete
                        ? 'border-emerald-200 bg-emerald-50/40'
                        : 'border-slate-200'
                    )}
                  >
                    <div className="flex items-center gap-3 relative z-10">
                      <div
                        className={cn(
                          'w-8 h-8 rounded-lg flex items-center justify-center shrink-0 border',
                          isError
                            ? 'bg-rose-50 border-rose-200 text-rose-500'
                            : isComplete
                            ? 'bg-emerald-50 border-emerald-200 text-emerald-600'
                            : 'bg-slate-50 border-slate-200 text-slate-400'
                        )}
                      >
                        <IconComponent className="w-4 h-4" />
                      </div>

                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <p className="text-xs font-medium text-slate-700 truncate">
                            {file.name}
                          </p>
                          <span className="text-[10px] font-mono text-slate-400 shrink-0">
                            {formatFileSize(file.size)}
                          </span>
                        </div>

                        <div className="flex items-center justify-between text-[11px] mt-1">
                          {isError ? (
                            <span className="text-rose-600 flex items-center gap-1">
                              <AlertCircle className="w-3 h-3 shrink-0" />
                              <span className="truncate">{file.errorMessage || 'Unggah gagal'}</span>
                            </span>
                          ) : isComplete ? (
                            <span className="text-emerald-600 flex items-center gap-1">
                              <Check className="w-3 h-3 shrink-0" />
                              <span>Terunggah</span>
                            </span>
                          ) : isProcessing ? (
                            <span className="text-slate-500 flex items-center gap-1.5 font-mono text-[10px]">
                              <span className="w-1.5 h-1.5 rounded-full bg-slate-400 animate-pulse" />
                              Memproses...
                            </span>
                          ) : (
                            <span className="text-slate-400 font-mono text-[10px]">
                              Mengunggah {file.progress}%
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="flex items-center gap-1 shrink-0">
                        {isError && (
                          <button
                            type="button"
                            onClick={() => handleRetryFile(file)}
                            className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors focus-ring cursor-pointer"
                            title="Ulangi unggah"
                            aria-label={`Ulangi unggah ${file.name}`}
                          >
                            <RotateCcw className="w-3.5 h-3.5" />
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => handleRemoveFile(file)}
                          className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition-colors focus-ring cursor-pointer"
                          title="Hapus file"
                          aria-label={`Hapus ${file.name}`}
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </div>

                    {(isUploading || isProcessing) && (
                      <div className="absolute bottom-0 left-0 right-0 h-[2px] bg-slate-100">
                        <motion.div
                          className="h-full bg-slate-900"
                          initial={{ width: '0%' }}
                          animate={{ width: `${file.progress}%` }}
                          transition={{ duration: 0.15, ease: 'easeOut' }}
                        />
                      </div>
                    )}
                  </motion.div>
                );
              })}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};
