import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule, ReactiveFormsModule } from '@angular/forms';
import { MatTabsModule } from '@angular/material/tabs';
import { MatFormFieldModule } from '@angular/material/form-field';
import { MatInputModule } from '@angular/material/input';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { MatCardModule } from '@angular/material/card';
import { MatSlideToggleModule } from '@angular/material/slide-toggle';
import { MatListModule } from '@angular/material/list';
import { MatDividerModule } from '@angular/material/divider';
import { MatChipsModule } from '@angular/material/chips';
import { MatProgressSpinnerModule } from '@angular/material/progress-spinner';
import { MatSnackBar, MatSnackBarModule } from '@angular/material/snack-bar';
import { MatDialog, MatDialogModule } from '@angular/material/dialog';
import { CredentialService } from '../services/credential.service';
import { LocalStorageService } from '../services/local-storage.service';
import { SyncService } from '../services/sync.service';
import { ConnectivityService } from '../services/connectivity.service';

@Component({
  selector: 'app-settings',
  standalone: true,
  imports: [
    CommonModule,
    FormsModule,
    ReactiveFormsModule,
    MatTabsModule,
    MatFormFieldModule,
    MatInputModule,
    MatButtonModule,
    MatIconModule,
    MatCardModule,
    MatSlideToggleModule,
    MatListModule,
    MatDividerModule,
    MatChipsModule,
    MatProgressSpinnerModule,
    MatSnackBarModule,
    MatDialogModule
  ],
  templateUrl: './settings.component.html',
  styleUrl: './settings.component.scss'
})
export class SettingsComponent implements OnInit {
  // Credentials tab
  baseUrl = '';
  email = '';
  apiToken = '';
  projectKey = '';
  isConnected = false;
  isTestingConnection = false;
  isSavingCredentials = false;

  // Local storage tab
  storageStats = {
    ticketCount: 0,
    storageSize: '0 KB'
  };
  localTickets: any[] = [];
  isLoadingStorage = false;

  // Sync options tab
  autoSyncEnabled = false;
  syncInterval = 30;
  lastSyncTime: Date | null = null;
  pendingTicketCount = 0;
  isSyncing = false;

  constructor(
    private snackBar: MatSnackBar,
    private dialog: MatDialog,
    private credentialService: CredentialService,
    private localStorageService: LocalStorageService,
    private syncService: SyncService,
    private connectivityService: ConnectivityService
  ) {}

  ngOnInit() {
    this.loadCredentialStatus();
    this.loadStorageStats();
    this.loadSyncOptions();
  }

  // Credentials tab methods
  async loadCredentialStatus() {
    try {
      const credentials = await this.credentialService.getCredentials();
      if (credentials) {
        this.baseUrl = credentials.baseUrl;
        this.email = credentials.email;
        this.projectKey = credentials.projectKey;
        this.isConnected = credentials.isValid || false;
      }
    } catch (error) {
      console.error('Failed to load credential status:', error);
    }
  }

  async saveCredentials() {
    // Validate form
    if (!this.validateCredentialForm()) {
      this.snackBar.open('Please fill in all required fields', 'Close', { duration: 3000 });
      return;
    }

    // Validate URL format
    if (!this.isValidUrl(this.baseUrl)) {
      this.snackBar.open('Please enter a valid JIRA URL', 'Close', { duration: 3000 });
      return;
    }

    this.isSavingCredentials = true;

    try {
      // Call CredentialService.saveCredentials
      await this.credentialService.saveCredentials({
        baseUrl: this.baseUrl,
        email: this.email,
        apiToken: this.apiToken,
        projectKey: this.projectKey
      });

      // Display success message
      this.isConnected = true;
      this.snackBar.open('Credentials saved and validated successfully', 'Close', { duration: 3000 });
    } catch (error: any) {
      // Display error message
      const errorMessage = error?.error?.detail || error?.message || 'Failed to save credentials';
      this.snackBar.open(`Error: ${errorMessage}`, 'Close', { duration: 5000 });
      this.isConnected = false;
    } finally {
      this.isSavingCredentials = false;
    }
  }

  async testConnection() {
    // Validate form
    if (!this.validateCredentialForm()) {
      this.snackBar.open('Please fill in all required fields', 'Close', { duration: 3000 });
      return;
    }

    this.isTestingConnection = true;

    try {
      // Test connection with current form values (without saving)
      const result = await this.credentialService.validateCredentials({
        baseUrl: this.baseUrl,
        email: this.email,
        apiToken: this.apiToken,
        projectKey: this.projectKey
      });

      // Display connection status
      if (result.isValid) {
        this.isConnected = true;
        const message = result.jiraUser 
          ? `Connection successful! Connected as ${result.jiraUser}` 
          : 'Connection successful! JIRA is reachable.';
        this.snackBar.open(message, 'Close', { duration: 3000 });
      } else {
        this.isConnected = false;
        const errorMessage = result.errorMessage || 'Connection failed. Please check your credentials.';
        this.snackBar.open(errorMessage, 'Close', { duration: 5000 });
      }
    } catch (error: any) {
      this.isConnected = false;
      const errorMessage = error?.error?.detail || error?.message || 'Connection test failed';
      this.snackBar.open(`Error: ${errorMessage}`, 'Close', { duration: 5000 });
    } finally {
      this.isTestingConnection = false;
    }
  }

  async clearCredentials() {
    // Implement confirmation dialog
    if (!confirm('Are you sure you want to clear stored credentials? You will need to re-enter them to use JIRA features.')) {
      return;
    }

    try {
      // Call CredentialService.clearCredentials
      await this.credentialService.clearCredentials();

      // Clear form fields
      this.baseUrl = '';
      this.email = '';
      this.apiToken = '';
      this.projectKey = '';
      this.isConnected = false;

      this.snackBar.open('Credentials cleared successfully', 'Close', { duration: 3000 });
    } catch (error: any) {
      const errorMessage = error?.error?.detail || error?.message || 'Failed to clear credentials';
      this.snackBar.open(`Error: ${errorMessage}`, 'Close', { duration: 5000 });
    }
  }

  validateCredentialForm(): boolean {
    return !!(this.baseUrl && this.email && this.apiToken && this.projectKey);
  }

  isValidUrl(url: string): boolean {
    try {
      const urlObj = new URL(url);
      return urlObj.protocol === 'http:' || urlObj.protocol === 'https:';
    } catch {
      return false;
    }
  }

  // Local storage tab methods
  async loadStorageStats() {
    this.isLoadingStorage = true;

    try {
      // Load and display storage statistics
      const stats = await this.localStorageService.getStorageStats();
      
      this.storageStats = {
        ticketCount: stats.ticketCount,
        storageSize: this.formatBytes(stats.storageSize)
      };

      // Load local tickets for display
      this.localTickets = await this.localStorageService.getAllTickets();
    } catch (error) {
      console.error('Failed to load storage stats:', error);
      this.snackBar.open('Failed to load storage statistics', 'Close', { duration: 3000 });
    } finally {
      this.isLoadingStorage = false;
    }
  }

  async exportLocalData() {
    try {
      // Call LocalStorageService.exportData
      const jsonData = await this.localStorageService.exportData();

      // Trigger file download with JSON data
      const blob = new Blob([jsonData], { type: 'application/json' });
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `smart-scrum-tickets-${new Date().toISOString().split('T')[0]}.json`;
      link.click();
      window.URL.revokeObjectURL(url);

      this.snackBar.open('Data exported successfully', 'Close', { duration: 3000 });
    } catch (error) {
      console.error('Failed to export data:', error);
      this.snackBar.open('Failed to export data', 'Close', { duration: 3000 });
    }
  }

  async importLocalData(event: any) {
    const file = event.target.files[0];
    if (!file) {
      return;
    }

    try {
      // Read file content
      const fileContent = await this.readFileAsText(file);

      // Call LocalStorageService.importData
      await this.localStorageService.importData(fileContent);

      // Refresh statistics after import
      await this.loadStorageStats();

      this.snackBar.open(`Data imported successfully from ${file.name}`, 'Close', { duration: 3000 });
    } catch (error: any) {
      console.error('Failed to import data:', error);
      const errorMessage = error?.message || 'Failed to import data';
      this.snackBar.open(`Error: ${errorMessage}`, 'Close', { duration: 5000 });
    }

    // Reset file input
    event.target.value = '';
  }

  async clearLocalStorage() {
    // Implement confirmation dialog
    if (!confirm('Are you sure you want to clear all local data? This will delete all pending tickets and cannot be undone.')) {
      return;
    }

    try {
      // Call LocalStorageService.clearAll
      await this.localStorageService.clearAll();

      // Refresh statistics after clearing
      this.localTickets = [];
      this.storageStats = {
        ticketCount: 0,
        storageSize: '0 KB'
      };

      this.snackBar.open('Local storage cleared successfully', 'Close', { duration: 3000 });
    } catch (error) {
      console.error('Failed to clear local storage:', error);
      this.snackBar.open('Failed to clear local storage', 'Close', { duration: 3000 });
    }
  }

  // Helper methods
  private formatBytes(bytes: number): string {
    if (bytes === 0) return '0 Bytes';
    
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    
    return Math.round((bytes / Math.pow(k, i)) * 100) / 100 + ' ' + sizes[i];
  }

  private readFileAsText(file: File): Promise<string> {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = (e) => {
        if (e.target?.result) {
          resolve(e.target.result as string);
        } else {
          reject(new Error('Failed to read file'));
        }
      };
      reader.onerror = () => reject(new Error('Failed to read file'));
      reader.readAsText(file);
    });
  }

  // Sync options tab methods
  async loadSyncOptions() {
    try {
      // Load current sync settings
      this.autoSyncEnabled = this.syncService.isAutoSyncEnabled();

      // Load pending ticket count
      const pendingTickets = await this.localStorageService.getPendingTickets();
      this.pendingTicketCount = pendingTickets.length;

      // Load last sync timestamp from localStorage
      const lastSync = localStorage.getItem('lastSyncTime');
      if (lastSync) {
        this.lastSyncTime = new Date(lastSync);
      }
    } catch (error) {
      console.error('Failed to load sync options:', error);
    }
  }

  toggleAutoSync() {
    // Implement auto-sync toggle
    if (this.autoSyncEnabled) {
      // Call SyncService.enableAutoSync
      this.syncService.enableAutoSync();
      this.snackBar.open('Auto-sync enabled. Pending tickets will sync automatically when connectivity is restored.', 'Close', { duration: 3000 });
    } else {
      // Call SyncService.disableAutoSync
      this.syncService.disableAutoSync();
      this.snackBar.open('Auto-sync disabled', 'Close', { duration: 3000 });
    }
  }

  async syncNow() {
    // Check if there are pending tickets
    if (this.pendingTicketCount === 0) {
      this.snackBar.open('No pending tickets to sync', 'Close', { duration: 3000 });
      return;
    }

    // Check connectivity
    if (!this.connectivityService.isOnline) {
      this.snackBar.open('Cannot sync: No internet connection', 'Close', { duration: 3000 });
      return;
    }

    this.isSyncing = true;

    try {
      // Call SyncService.syncAllPending
      const result = await this.syncService.syncAllPending();

      // Display sync progress and results
      this.lastSyncTime = new Date();
      localStorage.setItem('lastSyncTime', this.lastSyncTime.toISOString());

      // Update pending count
      await this.loadSyncOptions();

      // Display results
      if (result.failed === 0) {
        this.snackBar.open(`Sync completed successfully! ${result.successful} ticket(s) synced.`, 'Close', { duration: 3000 });
      } else {
        this.snackBar.open(`Sync completed: ${result.successful} successful, ${result.failed} failed`, 'Close', { duration: 5000 });
      }
    } catch (error: any) {
      console.error('Sync failed:', error);
      const errorMessage = error?.message || 'Sync failed';
      this.snackBar.open(`Error: ${errorMessage}`, 'Close', { duration: 5000 });
    } finally {
      this.isSyncing = false;
    }
  }
}
