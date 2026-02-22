import { Injectable } from '@angular/core';
import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { BehaviorSubject, Observable, firstValueFrom } from 'rxjs';
import { map } from 'rxjs/operators';
import { MatSnackBar } from '@angular/material/snack-bar';

export interface JiraCredentials {
  baseUrl: string;
  email: string;
  apiToken: string;
  projectKey: string;
  isValid?: boolean;
  lastValidated?: Date | null;
}

export interface CredentialValidationResult {
  isValid: boolean;
  errorMessage?: string;
  jiraUser?: string;
  availableProjects?: string[];
  message?: string;
}

export interface CredentialStatusResponse {
  isConfigured: boolean;
  source?: string;
  baseUrl?: string;
  email?: string;
}

@Injectable({
  providedIn: 'root'
})
export class CredentialService {
  private readonly apiUrl = '';
  
  // BehaviorSubject for credentials state
  private credentialsSubject = new BehaviorSubject<JiraCredentials | null>(null);
  public credentials$: Observable<JiraCredentials | null> = this.credentialsSubject.asObservable();
  
  // Observable for isConfigured state
  public isConfigured$: Observable<boolean> = this.credentials$.pipe(
    map(credentials => credentials !== null && credentials.isValid === true)
  );

  constructor(
    private http: HttpClient,
    private snackBar: MatSnackBar
  ) {
    // Load credentials on service initialization
    this.loadCredentialsOnInit();
  }

  private async loadCredentialsOnInit(): Promise<void> {
    try {
      const credentials = await this.getCredentials();
      if (credentials) {
        this.credentialsSubject.next(credentials);
      }
    } catch (error) {
      console.error('Failed to load credentials on init:', error);
    }
  }

  async saveCredentials(credentials: JiraCredentials): Promise<void> {
    try {
      // Call POST /credentials endpoint
      const response = await firstValueFrom(this.http.post<CredentialValidationResult>(
        `${this.apiUrl}/credentials`,
        {
          baseUrl: credentials.baseUrl,
          email: credentials.email,
          apiToken: credentials.apiToken,
          projectKey: credentials.projectKey
        }
      ));

      if (response && response.isValid) {
        // Update credentials$ BehaviorSubject on success
        const savedCredentials: JiraCredentials = {
          ...credentials,
          isValid: true,
          lastValidated: new Date()
        };
        this.credentialsSubject.next(savedCredentials);
        this.snackBar.open('Credentials saved successfully', 'Close', { duration: 3000 });
      } else {
        const errorMsg = response?.errorMessage || 'Credential validation failed';
        this.snackBar.open(errorMsg, 'Close', { duration: 5000 });
        throw new Error(errorMsg);
      }
    } catch (error: any) {
      console.error('Failed to save credentials:', error);
      
      // Display user-friendly error messages
      let errorMessage = 'Failed to save credentials';
      
      if (error instanceof HttpErrorResponse) {
        if (error.status === 401) {
          errorMessage = 'Invalid credentials. Please check your email and API token.';
        } else if (error.status === 0) {
          errorMessage = 'Cannot connect to server. Please check your network connection.';
        } else if (error.error?.detail) {
          errorMessage = error.error.detail;
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      this.snackBar.open(errorMessage, 'Close', { duration: 5000 });
      throw new Error(errorMessage);
    }
  }

  async getCredentials(): Promise<JiraCredentials | null> {
    try {
      // Call GET /credentials/status endpoint
      const response = await firstValueFrom(this.http.get<CredentialStatusResponse>(
        `${this.apiUrl}/credentials/status`
      ));

      if (response && response.isConfigured) {
        const credentials: JiraCredentials = {
          baseUrl: response.baseUrl || '',
          email: response.email || '',
          apiToken: '', // Token is not returned for security
          projectKey: '', // Project key not returned in status
          isValid: true,
          lastValidated: new Date()
        };
        return credentials;
      }
      return null;
    } catch (error: any) {
      console.error('Failed to get credentials:', error);
      
      // Log error but don't show snackbar for silent operations
      if (error instanceof HttpErrorResponse && error.status !== 0) {
        console.error('HTTP error getting credentials:', error.status, error.message);
      }
      
      return null;
    }
  }

  async clearCredentials(): Promise<void> {
    try {
      // Call DELETE /credentials endpoint
      await firstValueFrom(this.http.delete(`${this.apiUrl}/credentials`));
      
      // Update BehaviorSubject to null
      this.credentialsSubject.next(null);
      this.snackBar.open('Credentials cleared successfully', 'Close', { duration: 3000 });
    } catch (error: any) {
      console.error('Failed to clear credentials:', error);
      
      let errorMessage = 'Failed to clear credentials';
      if (error instanceof HttpErrorResponse && error.error?.detail) {
        errorMessage = error.error.detail;
      }
      
      this.snackBar.open(errorMessage, 'Close', { duration: 5000 });
      throw new Error(errorMessage);
    }
  }

  async validateCredentials(credentials: JiraCredentials): Promise<CredentialValidationResult> {
    try {
      // Call POST /credentials/validate endpoint for validation WITHOUT saving
      const response = await firstValueFrom(this.http.post<CredentialValidationResult>(
        `${this.apiUrl}/credentials/validate`,
        {
          baseUrl: credentials.baseUrl,
          email: credentials.email,
          apiToken: credentials.apiToken,
          projectKey: credentials.projectKey
        }
      ));

      if (response) {
        return response;
      }
      
      return {
        isValid: false,
        errorMessage: 'No response from server'
      };
    } catch (error: any) {
      console.error('Failed to validate credentials:', error);
      
      // Handle errors and return appropriate results
      let errorMessage = 'Validation failed';
      
      if (error instanceof HttpErrorResponse) {
        if (error.status === 401) {
          errorMessage = 'Invalid credentials. Please check your email and API token.';
        } else if (error.status === 0) {
          errorMessage = 'Cannot connect to server. Please check your network connection.';
        } else if (error.error?.detail) {
          errorMessage = error.error.detail;
        }
      } else if (error.message) {
        errorMessage = error.message;
      }
      
      return {
        isValid: false,
        errorMessage: errorMessage
      };
    }
  }

  async testConnection(): Promise<boolean> {
    try {
      // Call POST /credentials/test endpoint
      const response = await firstValueFrom(this.http.post<{ isConnected: boolean; message: string }>(
        `${this.apiUrl}/credentials/test`,
        {}
      ));

      if (response) {
        if (response.isConnected) {
          this.snackBar.open('Connection successful!', 'Close', { duration: 3000 });
        } else {
          this.snackBar.open(response.message || 'Connection failed', 'Close', { duration: 5000 });
        }
        return response.isConnected;
      }
      return false;
    } catch (error: any) {
      console.error('Failed to test connection:', error);
      
      let errorMessage = 'Connection test failed';
      if (error instanceof HttpErrorResponse) {
        if (error.status === 0) {
          errorMessage = 'Cannot connect to server. Please check your network connection.';
        } else if (error.error?.detail) {
          errorMessage = error.error.detail;
        }
      }
      
      this.snackBar.open(errorMessage, 'Close', { duration: 5000 });
      return false;
    }
  }
}
